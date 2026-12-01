"""Application configuration loaded from environment variables / .env file."""
from pathlib import Path
from typing import Literal
from urllib.parse import quote
from pydantic_settings import BaseSettings
from pydantic import Field
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
# Read the same file from the launcher, ASGI server and workers regardless of cwd.
# Export standard environment options (e.g. NO_PROXY) for libraries that read them.
load_dotenv(ENV_FILE)


class Settings(BaseSettings):
    deployment_mode: Literal["development", "production"] = "development"
    conversion_mode: Literal["auto", "local", "celery"] = "auto"
    furniture_checkpoint_seconds: float = Field(default=5.0, ge=1.0, le=30.0)
    # Server
    port: int = 15005
    host: str = "0.0.0.0"
    server_url: str = ""  # External URL for Unity/frontend (empty = auto "http://localhost:{port}")
    max_file_size: int = 524_288_000  # 500 MB

    # MySQL
    db_host: str = "localhost"
    db_port: int = 3306
    db_user: str = "root"
    db_password: str = ""
    db_name: str = "vr_platform"
    mysqldump_path: str = ""

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379

    # Auth
    jwt_secret: str = "vr-platform-dev-secret"
    jwt_expires_in: str = "24h"
    bcrypt_rounds: int = 10

    # Collaboration
    furniture_lock_timeout_seconds: float = 3.0
    websocket_join_timeout_seconds: float = 10.0

    # Campus furniture service (all paths are configurable because the
    # service has had more than one deployment address/API shape).
    furniture_service_url: str = ""
    furniture_list_path: str = "/api/furniturelist"
    furniture_model_path: str = "/load_model_glb"
    furniture_thumbnail_path: str = ""
    furniture_request_timeout_seconds: float = 30.0
    furniture_cache_max_mb: int = 2048
    no_proxy: str = ""  # Standard HTTP client variable, optional in .env.
    # How long the full model-id index is trusted before it is rebuilt. AI
    # layouts are validated against it, so a stale index only risks rejecting a
    # newly added catalogue entry, never accepting an unknown one.
    furniture_catalog_index_ttl_seconds: float = 3600.0
    furniture_catalog_index_page_size: int = 500
    furniture_catalog_index_concurrency: int = 8

    # AI layout service (optional campus-network dependency)
    ai_layout_service_url: str = ""
    ai_layout_generate_path: str = "/generate"
    ai_layout_connect_timeout_seconds: float = 5.0
    ai_layout_response_timeout_seconds: float = 90.0
    ai_layout_max_furniture: int = 100

    # Blender
    blender_path: str = "D:\\SteamLibrary\\steamapps\\common\\Blender\\blender.exe"
    blender_timeout_ms: int = 300_000  # 5 min

    # IfcConvert
    ifcconvert_path: str = "tools\\IfcConvert.exe"
    ifcconvert_timeout_ms: int = 600_000  # 10 min
    ifcconvert_threads: int = 1

    # Pipeline: Optimization
    pipeline_optimization_enabled: bool = True
    pipeline_merge_distance: float = 0.0001
    pipeline_decimate_ratio: float = 1.0
    pipeline_remove_loose: bool = True
    pipeline_triangulate: bool = True

    # Pipeline: Texture
    pipeline_texture_enabled: bool = True
    pipeline_texture_max_size: int = 4096
    pipeline_texture_format: str = "AUTO"

    # Pipeline: Compression (Draco via native Blender export)
    pipeline_compression_enabled: bool = True
    pipeline_draco_enabled: bool = True
    pipeline_draco_quantization_bits: int = 14

    # Pipeline: V-HACD Collision (server-side convex decomposition)
    pipeline_collision_enabled: bool = True
    pipeline_collision_vhacd_max_hulls: int = 32
    pipeline_collision_vhacd_resolution: int = 400_000
    pipeline_collision_vhacd_max_verts_per_hull: int = 64

    model_config = {"env_file": ENV_FILE, "env_file_encoding": "utf-8"}

    @property
    def db_url(self) -> str:
        return (
            f"mysql+aiomysql://{quote(self.db_user, safe='')}:{quote(self.db_password, safe='')}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
            f"?charset=utf8mb4"
        )

    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}/0"

    @property
    def blender_script_path(self) -> str:
        return str(PROJECT_ROOT / "blender" / "convert.py")

    @property
    def uploads_dir(self) -> str:
        return str(PROJECT_ROOT / "uploads")

    @property
    def models_dir(self) -> str:
        return str(PROJECT_ROOT / "models")

    @property
    def furniture_cache_dir(self) -> str:
        return str(PROJECT_ROOT / "cache" / "furniture")

    @property
    def planner_dist_dir(self) -> str:
        return str(PROJECT_ROOT / "planner" / "dist")


settings = Settings()
