"""Live smoke test against the real app object, with SQLite swapped in."""
import asyncio
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401  register models
from app.database import Base, get_session
from app.main import app

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}  {detail}")


async def main():
    tmp = Path(tempfile.mkdtemp(prefix="smoke_"))
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{tmp/'t.sqlite3'}", poolclass=NullPool
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async def override_session():
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = override_session

    # NOTE: deliberately NOT used as a context manager — entering it would run
    # the lifespan and hit the real MySQL engine (no .env present here).
    c = TestClient(app, raise_server_exceptions=False)
    try:
        r = c.get("/api/health")
        check("GET /api/health", r.status_code == 200, f"-> {r.status_code}")

        # static mount
        r = c.get("/planner/")
        check("GET /planner/ (StaticFiles mount)", r.status_code == 200,
              f"-> {r.status_code}")
        # the retired WebGL client's SPA is gone; only the planner is served
        r = c.get("/")
        check("GET / -> 404 (legacy SPA removed)", r.status_code == 404, f"-> {r.status_code}")

        # protection
        r = c.get("/api/scenes")
        check("GET /api/scenes without token -> 401", r.status_code == 401,
              f"-> {r.status_code}")
        r = c.get("/api/rooms")
        check("GET /api/rooms without token -> 401", r.status_code == 401,
              f"-> {r.status_code}")

        # register + login
        r = c.post("/api/auth/register",
                   json={"username": "smoke", "email": "s@e.com", "password": "secret123"})
        check("POST /api/auth/register -> 201", r.status_code == 201,
              f"-> {r.status_code} {r.text[:80]}")
        token = r.json().get("token", "") if r.status_code == 201 else ""
        h = {"Authorization": f"Bearer {token}"}

        r = c.post("/api/auth/login", json={"identifier": "smoke", "password": "secret123"})
        check("POST /api/auth/login (identifier) -> 200", r.status_code == 200,
              f"-> {r.status_code}")
        if r.status_code == 200:
            h = {"Authorization": f"Bearer {r.json()['token']}"}

        r = c.get("/api/auth/me", headers=h)
        check("GET /api/auth/me -> 200", r.status_code == 200, f"-> {r.status_code}")

        r = c.get("/api/rooms", headers=h)
        check("GET /api/rooms -> 200 {data:[]}", r.status_code == 200 and "data" in r.json(),
              f"-> {r.status_code} body={r.text[:70]}")

        # ---- upload: invalid extension ----
        r = c.post("/api/upload", headers=h,
                   files={"file": ("evil.exe", b"MZ\x00\x00", "application/octet-stream")},
                   data={"name": "x"})
        check("POST /api/upload invalid ext -> 400 (expect 400)", r.status_code == 400,
              f"-> {r.status_code} body={r.text[:90]}")

        # ---- upload: oversized file vs 500MB cap (declared size) ----
        big = b"v 0 0 0\n" * 1  # placeholder, real size test below
        r = c.post("/api/upload", headers=h,
                   files={"file": ("cube.obj", big, "text/plain")},
                   data={"name": "ok"})
        check("POST /api/upload valid .obj -> 201", r.status_code == 201,
              f"-> {r.status_code} body={r.text[:90]}")

        # ---- /load_model without any token ----
        r = c.post("/load_model", json={"id": "nonexistent-scene", "type": "model"})
        check("POST /load_model WITHOUT token -> not 401 (unauthenticated)",
              r.status_code != 401, f"-> {r.status_code} (this is the auth gap)")

        # ---- /load_model type=mtl ----
        r = c.post("/load_model", json={"id": "nonexistent-scene", "type": "mtl"})
        check("POST /load_model type=mtl -> 404 (mtl unsupported)", r.status_code == 404,
              f"-> {r.status_code} body={r.text[:80]}")

        # ---- zip without a model file ----
        import io, zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("readme.txt", "nothing here")
        r = c.post("/api/upload", headers=h,
                   files={"file": ("pack.zip", buf.getvalue(), "application/zip")},
                   data={"name": "z"})
        check("POST /api/upload zip w/o model -> 400", r.status_code == 400,
              f"-> {r.status_code} body={r.text[:80]}")

        # ---- malformed zip (regression: used to be an uncaught BadZipFile 500) ----
        r = c.post("/api/upload", headers=h,
                   files={"file": ("broken.zip", b"not-a-zip-at-all", "application/zip")},
                   data={"name": "b"})
        check("POST /api/upload malformed zip -> 400", r.status_code == 400,
              f"-> {r.status_code} body={r.text[:80]}")

        # ---- oversize guard: max_file_size temporarily lowered to 16 bytes ----
        from app.services import upload as upload_service
        original_max = upload_service.settings.max_file_size
        upload_service.settings.max_file_size = 16
        try:
            r = c.post("/api/upload", headers=h,
                       files={"file": ("oversize.obj", b"v 0 0 0\n" * 20, "text/plain")},
                       data={"name": "big"})
            check("POST /api/upload oversize -> 413", r.status_code == 413,
                  f"-> {r.status_code} body={r.text[:80]}")
        finally:
            upload_service.settings.max_file_size = original_max

        # ---- uppercase extension is normalized, not rejected ----
        r = c.post("/api/upload", headers=h,
                   files={"file": ("CubeUpper.OBJ", b"v 0 0 0\n", "text/plain")},
                   data={"name": "up"})
        check("POST /api/upload CubeUpper.OBJ -> 201", r.status_code == 201,
              f"-> {r.status_code} body={r.text[:80]}")
    finally:
        c.close()

    app.dependency_overrides.clear()
    await engine.dispose()

    print("\n===== SUMMARY =====")
    p = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"{p}/{len(RESULTS)} passed")
    for n, ok, d in RESULTS:
        if not ok:
            print(f"  FAILED: {n} {d}")


asyncio.run(main())
