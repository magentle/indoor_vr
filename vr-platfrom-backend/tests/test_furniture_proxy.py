import json

import httpx
import pytest

from app.config import Settings
from app.services.furniture_proxy import FurnitureProxy


class TemporarySettings(Settings):
    cache_root: str

    @property
    def furniture_cache_dir(self) -> str:
        return self.cache_root


@pytest.mark.asyncio
async def test_campus_assets_are_cached_and_available_offline(tmp_path, monkeypatch):
    config = TemporarySettings(
        cache_root=str(tmp_path),
        furniture_service_url="http://campus.test",
        furniture_thumbnail_path="/thumb/{id}",
        _env_file=None,
    )
    glb = b"glTF" + bytes(16)

    def upstream(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("furniturelist"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "chair-1",
                            "image": "/images/chair.png",
                            "category": {"category": "Chair"},
                        }
                    ],
                    "total": 1,
                },
            )
        if request.url.path.endswith("load_model_glb"):
            assert json.loads(request.content)["id"] == "chair-1"
            return httpx.Response(200, content=glb)
        if request.url.path.endswith("thumb/chair-1"):
            return httpx.Response(200, content=b"png", headers={"content-type": "image/png"})
        return httpx.Response(404)

    real_client = httpx.AsyncClient
    transport = httpx.MockTransport(upstream)
    monkeypatch.setattr(
        "app.services.furniture_proxy.httpx.AsyncClient",
        lambda **kwargs: real_client(transport=transport, **kwargs),
    )

    proxy = FurnitureProxy(config)
    catalog = await proxy.fetch_catalog(1, 20)
    assert catalog["data"][0]["model_id"] == "chair-1"
    assert await proxy.fetch_model("chair-1") == glb
    assert await proxy.fetch_thumbnail("chair-1") == (b"png", "image/png")

    # Simulate leaving the campus network: every previously fetched asset is
    # served from disk without constructing another HTTP client.
    config.furniture_service_url = ""
    offline = FurnitureProxy(config)
    assert (await offline.fetch_catalog(1, 20))["total"] == 1
    assert await offline.fetch_model("chair-1") == glb
    assert await offline.fetch_thumbnail("chair-1") == (b"png", "image/png")


@pytest.mark.asyncio
async def test_catalog_index_walks_every_page_and_persists(tmp_path, monkeypatch):
    config = TemporarySettings(
        cache_root=str(tmp_path),
        furniture_service_url="http://campus.test",
        furniture_catalog_index_page_size=2,
        _env_file=None,
    )
    pages = {
        1: [{"model_id": "a"}, {"model_id": "b"}],
        2: [{"model_id": "c"}],
    }

    def upstream(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        return httpx.Response(200, json={"data": pages[page], "total": 3})

    real_client = httpx.AsyncClient
    transport = httpx.MockTransport(upstream)
    monkeypatch.setattr(
        "app.services.furniture_proxy.httpx.AsyncClient",
        lambda **kwargs: real_client(transport=transport, **kwargs),
    )

    proxy = FurnitureProxy(config)
    assert await proxy.fetch_catalog_ids() == {"a", "b", "c"}

    # A later process reuses the persisted index instead of re-walking pages.
    config.furniture_service_url = ""
    offline = FurnitureProxy(config)
    assert await offline.fetch_catalog_ids() == {"a", "b", "c"}
