# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

VR Platform Backend — a Python FastAPI/WebSocket/MySQL server for the "3D扫描场景多人协作系统" (3D Scan Scene Multiplayer Collaboration System). Serves a Unity VR client with scene upload, model loading, furniture catalog, and real-time multi-user collaboration.

## Commands

```bash
pip install -r requirements.txt   # Install dependencies
python start.py                   # Start server (uvicorn on port 15005)
python tests/e2e_upload_test.py   # End-to-end upload + convert test (all 5 models)
python tests/batch_convert_test.py # Direct Blender batch conversion test
```

## Architecture

**Stack:** FastAPI (HTTP) + uvicorn (ASGI) + WebSocket on a single port (default 15005), MySQL via SQLAlchemy 2.0 async + aiomysql, Celery/Redis or local asyncio.Queue for async conversion.

**Layers:**
- `start.py` — Entry point: uvicorn startup
- `app/main.py` — FastAPI app factory, middleware, route registration, lifespan
- `app/config.py` — Pydantic Settings (reads all env vars from .env)
- `app/database.py` — SQLAlchemy 2.0 async engine + session factory
- `app/models/` — ORM models (accounts, scenes, vr_users, vr_furniture)
- `app/schemas/` — Pydantic response/request schemas (camelCase aliases for Unity compatibility)
- `app/api/` — HTTP route modules (health, auth, upload, scene, furniture, model_loader)
- `app/websocket/` — WebSocket connection manager, message handler, 100ms sync batcher
- `app/services/` — Business logic: auth (JWT/bcrypt), upload (validation/storage), converter (Blender/IfcConvert subprocess dispatch)
- `app/middleware/auth.py` — JWT Bearer token dependency injection
- `blender/convert.py` — Blender Python script for mesh import/export + collision generation + native Draco compression
- `celery_app/` — Celery app factory + convert task (distributed mode, requires Redis)
- `tools/IfcConvert.exe` — IfcOpenShell CLI for IFC → GLB conversion
- `public/` — Static frontend SPA (login, register, upload, scene list)

**Database tables (MySQL):**
| Table | Purpose |
|-------|---------|
| `accounts` | User accounts (username, email, bcrypt password hash) |
| `vr_users` | Connected user sessions |
| `vr_furniture` | Runtime furniture state (collaboration room) |
| `scenes` | Uploaded scene files metadata (with user_id, collision_path) |
| `furniture_catalog` | Static furniture asset catalog |

## WebSocket Protocol

Unity client (`NetworkManager.cs`) speaks a fixed JSON protocol over WebSocket. All messages have a `type` field.

**Client → Server:** `join`, `ping`, `create_furniture`, `drag_update`, `delete_furniture`
**Server → Client:** `welcome`, `pong`, `sync_full`, `create_furniture`, `drag_update`, `delete_furniture`, `user_online`, `user_offline`, `error`

**Critical format difference:** `sync_full` state items use **flat** field names (`pos_x`, `pos_y`, `pos_z`, etc.) while all other messages use **nested** objects (`pos: {x, y, z}`). The Unity client's `NetworkManager.cs` reads `sync_full` with flat field access — see `app/websocket/handler.py:send_sync_full()`.

**Message order on join:** `welcome` → `sync_full` → `user_online` (must be in this exact order).

**Payload format:** Supports both `{payload: {...}}` and flat `{objectId, ...}` — see `handler.py:_extract_payload()`.

## HTTP Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/health` | Health check |
| POST | `/api/auth/register` | User registration (JWT returned) |
| POST | `/api/auth/login` | User login (JWT returned) |
| GET | `/api/auth/me` | Current user info (auth required) |
| POST | `/api/upload` | Scene file upload — multipart, supports ZIP archives, auth required |
| GET | `/api/scenes` | List current user's scenes (auth required) |
| GET | `/api/scene/{id}` | Scene metadata with ownership check |
| GET | `/api/scene/{id}/status` | Scene processing status with ownership check |
| DELETE | `/api/scene/{id}` | Delete scene + cleanup files |
| GET | `/api/furniture/list` | Furniture catalog |
| GET | `/api/furniture/{id}` | Furniture detail |
| POST | `/load_model` | Model content by ID — type: `model`, `collision`, or `mtl` (no /api prefix!) |
| GET | `/load_texture/{id}` | Texture PNG by ID (no /api prefix!) |
| GET | `/` | Static frontend SPA (login/register/upload/list) |

## Format Conversion Pipeline

Uploaded 3D files are automatically converted to `.glb` via an async queue. Supports Celery (distributed, requires Redis) with automatic fallback to local asyncio.Queue. All subprocess calls run via `loop.run_in_executor()` to avoid blocking the event loop.

| Format | Converter | Method |
|--------|-----------|--------|
| `.obj` `.ply` `.stl` `.fbx` `.usd/.usdc/.usdz` `.abc` `.gltf` | Blender | `spawn blender.exe --python convert.py -- <in> <out> <options>` |
| `.glb` | Direct copy | `shutil.copyfile` (no conversion) |
| `.ifc` | IfcConvert | `spawn IfcConvert.exe --use-element-guids -j <n> <in.ifc> <out.glb>` |
| `.zip` | Extract → Blender | ZIP archive with OBJ+MTL+textures extracted, then same as OBJ path |

### Pipeline Stages (quality-preserving)

1. **Import** — Blender imports the source format
2. **Clear animation data** — Remove all animation data from imported objects
3. **Texture** — Resize only if > 4096px, keep original format (NONE = no conversion)
4. **Gentle optimization** — Merge vertices (0.1mm) → triangulate → delete loose (NO decimation by default)
5. **Export OBJ for collision** — Uncompressed triangulated OBJ → Python `trimesh` + `vhacdx` V-HACD convex decomposition → export `{id}_collision.glb` (multiple convex hulls)
6. **Export GLB** — Main visual model with native Draco compression
7. **Cleanup** — Purge orphan data blocks + delete temp OBJ

**Status flow:** `uploaded` → `processing` → `completed` / `failed`

**Output:**
- `models/{sceneId}.glb` — Visual model (Draco compressed via Blender native export)
- `models/{sceneId}_collision.glb` — V-HACD convex hulls (32 hulls, ≤64 verts each, ~50KB)
- Temp files cleaned up automatically after conversion

## Converting Multiple Models via Batch Test

```bash
python tests/batch_convert_test.py    # Direct Blender subprocess (fast)
python tests/e2e_upload_test.py       # Full API pipeline (upload → convert → download)
```

## Environment Variables (.env)

Key variables (see `.env.example` for all):

| Variable | Default | Purpose |
|----------|---------|---------|
| `DB_HOST/DB_USER/DB_PASSWORD/DB_NAME` | — | MySQL connection (required) |
| `BLENDER_PATH` | — | Blender executable path |
| `BLENDER_TIMEOUT_MS` | `300000` | Blender conversion timeout (ms) |
| `IFCCONVERT_PATH` | `tools\\IfcConvert.exe` | IfcConvert executable |
| `REDIS_HOST/REDIS_PORT` | — | Redis for Celery (optional, local queue fallback) |
| `PIPELINE_TEXTURE_FORMAT` | `AUTO` | glTF image export format: AUTO/JPEG/PNG/WEBP (NONE = skip images) |
| `PIPELINE_TEXTURE_MAX_SIZE` | `4096` | Max texture dimension before resize |
| `PIPELINE_DECIMATE_RATIO` | `1.0` | Decimation ratio (1.0 = off) |
| `PIPELINE_COLLISION_ENABLED` | `true` | Generate V-HACD collision mesh |
| `PIPELINE_COLLISION_VHACD_MAX_HULLS` | `32` | Max convex hulls per model |
| `PIPELINE_COLLISION_VHACD_RESOLUTION` | `400000` | V-HACD voxel resolution |
| `PIPELINE_COLLISION_VHACD_MAX_VERTS_PER_HULL` | `64` | Max vertices per convex hull |
| `PIPELINE_DRACO_ENABLED` | `true` | Draco mesh compression |

## OBJ Material/Texture Import

OBJ files exported from 3ds Max have this standard structure:
```
model/
  source/
    model.obj          ← mtllib model.mtl
    model.mtl           ← map_Kd ..\textures\model_001.jpg
  textures/
    model_001.jpg ...
```

Blender 4.x `bpy.ops.wm.obj_import()` resolves texture paths as follows:
1. Reads `mtllib` directive from OBJ → finds MTL in same directory
2. Resolves texture paths in MTL relative to the MTL file location
3. Falls back to searching by basename in the same directory if the path fails

Both original structure (source/ + textures/) and flat layout work correctly. The API upload flow packs all files flat in a single directory per scene, and Blender finds textures via the basename fallback.

### Critical Compatibility Notes

- `sync_full` uses **flat fields** (`pos_x`, `pos_y`...) — not nested objects
- `/load_model` and `/load_texture/:id` have **no `/api` prefix**
- Furniture catalog responses use **snake_case** (not camelCase)
- `srvTs` is **milliseconds** timestamp
- Drag update broadcast includes `from` (sender clientId) and `srvTs`
