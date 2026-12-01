"""Adapter and on-demand cache for the campus furniture service."""
from __future__ import annotations

import asyncio
import hashlib
import json
import math
import time
from pathlib import Path
from urllib.parse import quote, urljoin

import httpx

from app.config import Settings


class FurnitureProxyError(RuntimeError):
    pass


class FurnitureServiceUnavailable(FurnitureProxyError):
    pass


class FurnitureAssetNotFound(FurnitureProxyError):
    pass


class FurnitureProxy:
    def __init__(self, config: Settings):
        self.config = config
        self._thumbnail_urls: dict[str, str] = {}
        self._catalog_ids: set[str] | None = None
        self._catalog_ids_refreshed_at = 0.0
        self._catalog_ids_lock = asyncio.Lock()

    @property
    def enabled(self) -> bool:
        return bool(self.config.furniture_service_url.strip())

    def _url(self, path: str) -> str:
        return f"{self.config.furniture_service_url.rstrip('/')}/{path.lstrip('/')}"

    def _cache_path(self, model_id: str, asset_type: str, extension: str) -> Path:
        digest = hashlib.sha256(f"{asset_type}:{model_id}".encode("utf-8")).hexdigest()
        root = Path(self.config.furniture_cache_dir)
        root.mkdir(parents=True, exist_ok=True)
        return root / f"{digest}{extension}"

    async def fetch_catalog(self, page: int, page_size: int) -> dict:
        cache = self._cache_path(f"{page}:{page_size}", "catalog", ".json")
        if not self.enabled:
            if cache.is_file():
                return json.loads(cache.read_text(encoding="utf-8"))
            raise FurnitureServiceUnavailable("Campus furniture service is not configured")

        try:
            async with httpx.AsyncClient(
                timeout=self.config.furniture_request_timeout_seconds
            ) as client:
                response = await client.get(
                    self._url(self.config.furniture_list_path),
                    params={"page": page, "page_size": page_size},
                )
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            if cache.is_file():
                return json.loads(cache.read_text(encoding="utf-8"))
            raise FurnitureServiceUnavailable(
                "Campus furniture service is unavailable"
            ) from exc

        if isinstance(payload, list):
            raw_items = payload
            total = len(payload)
        elif isinstance(payload, dict):
            raw_items = payload.get("data") or []
            total = int(payload.get("total", len(raw_items)))
        else:
            raise FurnitureServiceUnavailable("Unexpected furniture catalog response")

        items = []
        for raw in raw_items:
            if not isinstance(raw, dict):
                continue
            model_id = str(raw.get("model_id") or raw.get("id") or "").strip()
            if not model_id:
                continue
            category = raw.get("category") if isinstance(raw.get("category"), dict) else {}
            super_category = category.get("super_category", category.get("super-category", ""))
            image = str(raw.get("image") or "")
            if image:
                self._thumbnail_urls[model_id] = urljoin(
                    self.config.furniture_service_url.rstrip("/") + "/",
                    image,
                )
            items.append(
                {
                    "model_id": model_id,
                    # Browser <img> requests cannot attach the Bearer header. The
                    # catalog itself is authenticated, while this shared asset URL
                    # can be fetched by both Web and the Unity loader.
                    "image": f"/load_thumbnail/{quote(model_id, safe='')}",
                    "server_url": "",
                    "category": {
                        "category": str(category.get("category") or raw.get("name") or model_id),
                        "material": str(category.get("material") or ""),
                        "model_id": model_id,
                        "style": str(category.get("style") or ""),
                        "super_category": str(super_category or ""),
                        "theme": str(category.get("theme") or ""),
                    },
                }
            )
        result = {"data": items, "total": total, "page": page, "page_size": page_size}
        cache.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        return result

    async def fetch_catalog_ids(self) -> set[str]:
        """Return every model id the campus service can currently serve.

        AI layouts are generated from the upstream's own 3D-FUTURE dataset, so
        the ids in its response have to be checked against the *whole* catalogue
        rather than the slice the browser happened to page in. The set is cached
        in memory and on disk because walking all pages is expensive.
        """
        ttl = self.config.furniture_catalog_index_ttl_seconds
        if (
            self._catalog_ids is not None
            and time.monotonic() - self._catalog_ids_refreshed_at < ttl
        ):
            return self._catalog_ids

        async with self._catalog_ids_lock:
            # Another coroutine may have refreshed it while we waited.
            if (
                self._catalog_ids is not None
                and time.monotonic() - self._catalog_ids_refreshed_at < ttl
            ):
                return self._catalog_ids

            model_ids, age = await self._load_catalog_ids(ttl)
            self._catalog_ids = model_ids
            self._catalog_ids_refreshed_at = time.monotonic() - age
            return self._catalog_ids

    def _catalog_index_path(self) -> Path:
        return self._cache_path("catalog-index", "ids", ".json")

    def _read_cached_catalog_ids(self) -> tuple[set[str] | None, float]:
        cache = self._catalog_index_path()
        if not cache.is_file():
            return None, 0.0
        try:
            model_ids = set(json.loads(cache.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return None, 0.0
        return model_ids or None, max(0.0, time.time() - cache.stat().st_mtime)

    async def _load_catalog_ids(self, ttl: float) -> tuple[set[str], float]:
        cached, age = self._read_cached_catalog_ids()
        if cached is not None and age < ttl:
            return cached, age
        if not self.enabled:
            if cached is not None:
                return cached, age
            raise FurnitureServiceUnavailable("Campus furniture service is not configured")

        page_size = max(1, self.config.furniture_catalog_index_page_size)
        try:
            first = await self.fetch_catalog(1, page_size)
            first_items = first.get("data") or []
            total = int(first.get("total") or 0)
            model_ids = {str(item["model_id"]) for item in first_items}
            pages = math.ceil(total / page_size) if total > len(first_items) else 1

            if pages > 1:
                limit = max(1, self.config.furniture_catalog_index_concurrency)
                semaphore = asyncio.Semaphore(limit)

                async def fetch_page(page: int) -> dict:
                    async with semaphore:
                        return await self.fetch_catalog(page, page_size)

                for payload in await asyncio.gather(
                    *(fetch_page(page) for page in range(2, pages + 1))
                ):
                    model_ids.update(
                        str(item["model_id"]) for item in payload.get("data") or []
                    )
            elif len(first_items) >= page_size:
                # The service did not report a total; walk pages until short.
                page = 2
                while page <= 1000:
                    payload = await self.fetch_catalog(page, page_size)
                    items = payload.get("data") or []
                    model_ids.update(str(item["model_id"]) for item in items)
                    if len(items) < page_size:
                        break
                    page += 1
        except FurnitureServiceUnavailable:
            # A partial index would silently reject valid furniture, so fall
            # back to the last complete snapshot instead.
            if cached is not None:
                return cached, age
            raise

        if not model_ids:
            raise FurnitureServiceUnavailable("Campus furniture catalogue is empty")
        try:
            self._catalog_index_path().write_text(
                json.dumps(sorted(model_ids), ensure_ascii=False), encoding="utf-8"
            )
        except OSError:
            # The index is still usable in memory; a read-only cache directory
            # should not fail the layout request.
            pass
        return model_ids, 0.0

    async def fetch_model(self, model_id: str, asset_type: str = "model") -> bytes:
        if not model_id or len(model_id) > 255:
            raise FurnitureAssetNotFound("Invalid model id")
        if asset_type not in {"model", "collision"}:
            raise FurnitureAssetNotFound("Unsupported furniture asset type")

        cached = self._cache_path(model_id, asset_type, ".glb")
        if cached.is_file() and cached.stat().st_size > 0:
            return cached.read_bytes()
        if not self.enabled:
            raise FurnitureServiceUnavailable("Campus furniture service is not configured")

        try:
            async with httpx.AsyncClient(
                timeout=self.config.furniture_request_timeout_seconds
            ) as client:
                response = await client.post(
                    self._url(self.config.furniture_model_path),
                    json={"id": model_id, "type": asset_type},
                )
                if response.status_code == 404:
                    raise FurnitureAssetNotFound("Furniture asset not found")
                response.raise_for_status()
                data = response.content
        except FurnitureAssetNotFound:
            raise
        except httpx.HTTPError as exc:
            raise FurnitureServiceUnavailable(
                "Campus furniture service is unavailable"
            ) from exc

        if len(data) < 12 or data[:4] != b"glTF":
            raise FurnitureProxyError("Furniture service returned an invalid GLB")
        cached.write_bytes(data)
        return data

    async def fetch_thumbnail(self, model_id: str) -> tuple[bytes, str]:
        cached = self._cache_path(model_id, "thumbnail", ".img")
        mime_file = cached.with_suffix(".mime")
        if cached.is_file() and mime_file.is_file():
            return cached.read_bytes(), mime_file.read_text(encoding="utf-8")

        url = ""
        if self.config.furniture_thumbnail_path:
            path = self.config.furniture_thumbnail_path.format(id=quote(model_id, safe=""))
            url = self._url(path)
        else:
            url = self._thumbnail_urls.get(model_id, "")
        if not url:
            raise FurnitureAssetNotFound("Furniture thumbnail not found")

        try:
            async with httpx.AsyncClient(
                timeout=self.config.furniture_request_timeout_seconds
            ) as client:
                response = await client.get(url)
                if response.status_code == 404:
                    raise FurnitureAssetNotFound("Furniture thumbnail not found")
                response.raise_for_status()
        except FurnitureAssetNotFound:
            raise
        except httpx.HTTPError as exc:
            raise FurnitureServiceUnavailable(
                "Campus furniture service is unavailable"
            ) from exc

        mime = response.headers.get("content-type", "image/png").split(";")[0]
        if not mime.startswith("image/"):
            raise FurnitureProxyError("Furniture service returned an invalid image")
        cached.write_bytes(response.content)
        mime_file.write_text(mime, encoding="utf-8")
        return response.content, mime
