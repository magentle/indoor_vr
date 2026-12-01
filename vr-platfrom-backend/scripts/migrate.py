"""Backup and idempotently migrate the MySQL collaboration schema."""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pymysql

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.config import settings  # noqa: E402

SYSTEM_DEMO_SCENES = (
    ("Hotel_compact", "紧凑大床客房 · 27㎡", "Hotel_compact.glb", "Hotel", (0, 0, 0)),
    ("Hotel_twin", "标准双床客房 · 36㎡", "Hotel_twin.glb", "Hotel", (0, 0, 0)),
    ("Hotel_suite", "分区套房 · 51㎡", "Hotel_suite.glb", "Hotel", (0, 0, 0)),
    ("ai_empty_room", "AI blank room", "AI_empty_room.glb", "AI", (0, 0, 0)),
    ("Hotel_standard", "标准酒店客房 · 空房样板", "Hotel_standard.glb", "Hotel", (0, 0, 0)),
    ("Basement_props", "Basement props", "Basement_props.glb", "-1F", (0, -3, 0)),
    ("Bathroom_downstairs", "Bathroom downstairs", "Bathroom_downstairs.glb", "1F", (-12, 0, 6)),
    ("Dining_room", "Dining room", "Dining_room.glb", "1F", (8, 0, -4)),
    ("Hallway_downstairs", "Hallway downstairs", "Hallway_downstairs.glb", "1F", (6, 0, -3)),
    ("Kitchen", "Kitchen", "Kitchen.glb", "1F", (1.5, 1.5, -7)),
    ("Living_room", "Living room", "Living_room.glb", "1F", (8.5, 0, 1.5)),
    ("TV_room", "TV room", "TV_room.glb", "1F", (-10.5, 1, -1.5)),
    ("Bathroom_upstairs", "Bathroom upstairs", "Bathroom_upstairs.glb", "2F", (-2, 3, 4)),
    ("Bedroom_girl", "Bedroom girl", "Bedroom_girl.glb", "2F", (7, 3, 2)),
    ("Bedroom_master", "Bedroom master", "Bedroom_master.glb", "2F", (-10.5, 3, 4.5)),
    ("Guest_room", "Guest room", "Guest_room.glb", "2F", (7, 3, -4)),
    ("Guest_room_closet", "Guest room closet", "Guest_room_closet.glb", "2F", (3, 3, -5.5)),
    ("Hallway_upstairs", "Hallway upstairs", "Hallway_upstairs.glb", "2F", (-6, 3, 0.5)),
    ("Laundry_room", "Laundry room", "Laundry_room.glb", "2F", (-2.5, 4, -5.5)),
    ("Office", "Office", "Office.glb", "2F", (-11, 3, -1)),
)


async def ensure_tables_exist() -> None:
    """Create only missing tables before applying guarded column upgrades."""
    from app.database import Base, engine
    import app.models  # noqa: F401

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    await engine.dispose()


def connect():
    return pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        database=settings.db_name,
        charset="utf8mb4",
        autocommit=False,
    )


def backup_database() -> Path:
    configured = settings.mysqldump_path.strip()
    candidates = [
        configured,
        shutil.which("mysqldump") or "",
        r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe",
        r"C:\Program Files\MySQL\MySQL Workbench 8.0\mysqldump.exe",
        r"C:\xampp\mysql\bin\mysqldump.exe",
        r"D:\xampp\mysql\bin\mysqldump.exe",
    ]
    executable = next(
        (candidate for candidate in candidates if candidate and Path(candidate).is_file()),
        None,
    )
    if not executable:
        raise RuntimeError(
            "mysqldump was not found; set MYSQLDUMP_PATH in .env"
        )
    backup_dir = PROJECT_ROOT / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    output = backup_dir / f"{settings.db_name}_{datetime.now():%Y%m%d_%H%M%S}.sql"
    env = os.environ.copy()
    env["MYSQL_PWD"] = settings.db_password
    command = [
        executable,
        f"--host={settings.db_host}",
        f"--port={settings.db_port}",
        f"--user={settings.db_user}",
        "--single-transaction",
        "--no-tablespaces",
        "--routines",
        "--events",
        "--result-file",
        str(output),
        settings.db_name,
    ]
    result = subprocess.run(command, env=env, check=False)
    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        output.unlink(missing_ok=True)
        raise RuntimeError("mysqldump failed; migration was not started")
    return output


def column_exists(cursor, table: str, column: str) -> bool:
    cursor.execute(
        """
        SELECT 1 FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND COLUMN_NAME=%s
        """,
        (settings.db_name, table, column),
    )
    return cursor.fetchone() is not None


def index_exists(cursor, table: str, index: str) -> bool:
    cursor.execute(
        """
        SELECT 1 FROM information_schema.STATISTICS
        WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND INDEX_NAME=%s
        """,
        (settings.db_name, table, index),
    )
    return cursor.fetchone() is not None


def add_column(cursor, table: str, column: str, definition: str) -> None:
    if not column_exists(cursor, table, column):
        cursor.execute(f"ALTER TABLE `{table}` ADD COLUMN `{column}` {definition}")


def apply_room_collaboration_migration(cursor) -> None:
    add_column(cursor, "rooms", "is_system", "BOOLEAN NOT NULL DEFAULT FALSE")
    cursor.execute("ALTER TABLE rooms MODIFY COLUMN created_by VARCHAR(36) NULL")

    add_column(
        cursor,
        "vr_furniture",
        "room_id",
        "VARCHAR(36) NOT NULL DEFAULT 'default'",
    )
    add_column(cursor, "vr_furniture", "created_by", "VARCHAR(36) NULL")
    if not index_exists(cursor, "vr_furniture", "idx_vr_furniture_room"):
        cursor.execute(
            "CREATE INDEX idx_vr_furniture_room ON vr_furniture (room_id)"
        )
    if not index_exists(cursor, "vr_furniture", "idx_vr_furniture_room_updated"):
        cursor.execute(
            "CREATE INDEX idx_vr_furniture_room_updated "
            "ON vr_furniture (room_id, updated_at)"
        )

    add_column(cursor, "vr_users", "account_id", "VARCHAR(36) NULL")
    add_column(cursor, "vr_users", "username", "VARCHAR(50) NULL")
    add_column(
        cursor,
        "vr_users",
        "client_type",
        "VARCHAR(16) NOT NULL DEFAULT 'legacy'",
    )
    add_column(
        cursor,
        "vr_users",
        "room_id",
        "VARCHAR(36) NOT NULL DEFAULT 'default'",
    )

    cursor.execute(
        """
        INSERT INTO rooms
            (id, name, scene_id, created_by, is_active, is_system,
             created_at, updated_at)
        SELECT 'default', 'Legacy Default Room', NULL, NULL, TRUE, TRUE,
               NOW(), NOW()
        WHERE NOT EXISTS (SELECT 1 FROM rooms WHERE id='default')
        """
    )
    cursor.execute(
        "UPDATE vr_furniture SET room_id='default' "
        "WHERE room_id IS NULL OR room_id=''"
    )


def apply_system_demo_scenes_migration(cursor) -> None:
    add_column(cursor, "scenes", "is_system", "BOOLEAN NOT NULL DEFAULT FALSE")
    if not index_exists(cursor, "scenes", "idx_scenes_is_system"):
        cursor.execute("CREATE INDEX idx_scenes_is_system ON scenes (is_system)")

    statement = """
        INSERT INTO scenes
            (id, name, original_filename, file_path, model_path,
             collision_path, status, `metadata`, user_id, is_system,
             created_at, updated_at)
        VALUES
            (%s, %s, %s, %s, NULL, NULL, 'completed', %s, NULL, TRUE,
             NOW(), NOW())
        ON DUPLICATE KEY UPDATE
            name=VALUES(name),
            original_filename=VALUES(original_filename),
            file_path=VALUES(file_path),
            model_path=NULL,
            collision_path=NULL,
            status='completed',
            `metadata`=VALUES(`metadata`),
            user_id=NULL,
            is_system=TRUE,
            updated_at=NOW()
    """
    for demo_id, name, filename, floor, position in SYSTEM_DEMO_SCENES:
        cursor.execute(
            statement,
            (
                f"demo-{demo_id}",
                name,
                filename,
                f"planner/public/assets/models/{filename}",
                json.dumps(
                    {
                        "demoId": demo_id,
                        "floor": floor,
                        "position": list(position),
                    },
                    ensure_ascii=False,
                ),
            ),
        )


def apply_demo_furniture_compatibility_migration(cursor) -> None:
    """Do not hide baked furniture in pre-seed rooms.

    Existing rooms that already have demo rows were created or migrated after
    the detachable-furniture feature; the others retain the original shell.
    """
    add_column(cursor, "rooms", "demo_furniture_initialized", "BOOLEAN NOT NULL DEFAULT FALSE")
    cursor.execute(
        """
        UPDATE rooms AS room SET demo_furniture_initialized=TRUE
        WHERE EXISTS (
            SELECT 1 FROM vr_furniture AS furniture
            WHERE furniture.room_id=room.id
              AND furniture.object_id LIKE 'demo:%'
        )
        """
    )


def apply_hotel_standard_scene_migration(cursor) -> None:
    """Register only the new template; never rewrite existing demo records."""
    demo_id, name, filename, floor, position = next(
        item for item in SYSTEM_DEMO_SCENES if item[0] == "Hotel_standard"
    )
    asset = PROJECT_ROOT / "planner" / "public" / "assets" / "models" / filename
    if not asset.is_file():
        raise FileNotFoundError(f"Hotel room shell is missing: {asset}")
    cursor.execute(
        """
        INSERT INTO scenes
            (id, name, original_filename, file_path, model_path,
             collision_path, status, `metadata`, user_id, is_system,
             created_at, updated_at)
        VALUES
            (%s, %s, %s, %s, NULL, NULL, 'completed', %s, NULL, TRUE,
             NOW(), NOW())
        ON DUPLICATE KEY UPDATE id=id
        """,
        (
            f"demo-{demo_id}", name, filename,
            f"planner/public/assets/models/{filename}",
            json.dumps({"demoId": demo_id, "floor": floor,
                        "position": list(position)}, ensure_ascii=False),
        ),
    )


def apply_hotel_collection_migration(cursor) -> None:
    for demo_id, name, filename, floor, position in SYSTEM_DEMO_SCENES:
        if demo_id not in {"Hotel_compact", "Hotel_twin", "Hotel_suite"}:
            continue
        asset = PROJECT_ROOT / "planner/public/assets/models" / filename
        collision = PROJECT_ROOT / "planner/public/assets/collisions" / filename
        if not asset.is_file() or not collision.is_file():
            raise FileNotFoundError(f"Hotel visual/collision asset missing: {demo_id}")
        cursor.execute(
            """INSERT INTO scenes
            (id,name,original_filename,file_path,collision_path,status,`metadata`,user_id,is_system,created_at,updated_at)
            VALUES (%s,%s,%s,%s,%s,'completed',%s,NULL,TRUE,NOW(),NOW())
            ON DUPLICATE KEY UPDATE id=id""",
            (f"demo-{demo_id}", name, filename,
             f"planner/public/assets/models/{filename}",
             f"planner/public/assets/collisions/{filename}",
             json.dumps({"demoId": demo_id, "floor": floor, "position": list(position)}, ensure_ascii=False)),
        )
def apply_ai_blank_room_dimensions_migration(cursor) -> None:
    """Persist the floor plan an AI layout adopted for the blank room.

    Existing rows stay NULL: they were never resized, so clients keep their
    defaults. Only the AI layout endpoint writes these columns.
    """
    add_column(cursor, "rooms", "room_width", "DOUBLE NULL")
    add_column(cursor, "rooms", "room_depth", "DOUBLE NULL")
    add_column(cursor, "rooms", "room_height", "DOUBLE NULL")



MIGRATIONS = (
    ("001_room_scoped_collaboration", apply_room_collaboration_migration),
    ("002_system_demo_scenes", apply_system_demo_scenes_migration),
    ("003_ai_empty_room_scene", apply_system_demo_scenes_migration),
    ("004_demo_furniture_compatibility", apply_demo_furniture_compatibility_migration),
    ("005_hotel_standard_scene", apply_hotel_standard_scene_migration),
    ("006_hotel_collection", apply_hotel_collection_migration),
    ("005_ai_blank_room_dimensions", apply_ai_blank_room_dimensions_migration),

)


def apply_migrations() -> list[str]:
    connection = connect()
    applied: list[str] = []
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version VARCHAR(100) PRIMARY KEY,
                    applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
            for version, migration in MIGRATIONS:
                cursor.execute(
                    "SELECT 1 FROM schema_migrations WHERE version=%s",
                    (version,),
                )
                if cursor.fetchone():
                    continue
                migration(cursor)
                cursor.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s)",
                    (version,),
                )
                applied.append(version)
        connection.commit()
        return applied
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def verify_schema_after_migration() -> int:
    """Re-inspect the database and report whether it now matches the ORM.

    A migration that silently no-ops (a missing privilege, a partially applied
    run) would otherwise leave the database broken while this script reports
    success.  Reusing app.schema_guard keeps a single source of truth.
    """
    from app.database import engine
    from app.schema_guard import format_report, verify_schema

    async def _run() -> list[str]:
        try:
            return await verify_schema(engine)
        finally:
            await engine.dispose()

    missing = asyncio.run(_run())
    if missing:
        # Reuse the shared diagnosis, but drop the "run migrate.py" remediation:
        # we are inside migrate.py, and re-running it cannot create a column no
        # migration defines.
        print(
            "Post-migration schema check FAILED:\n"
            + format_report(missing, fix_command=False),
            file=sys.stderr,
        )
        return 1
    print("Post-migration schema check: OK")
    return 0


def auto_migrate() -> None:
    """Serialize startup upgrades; back up before applying any pending migration."""
    import hashlib
    connection = connect()
    lock = 'smartlayout-migrate-' + hashlib.sha256(settings.db_name.encode()).hexdigest()[:32]
    acquired = False
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT GET_LOCK(%s, 120)', (lock,))
            acquired = cursor.fetchone()[0] == 1
            if not acquired:
                raise RuntimeError('Database migration lock unavailable; startup stopped')
            cursor.execute("SHOW TABLES LIKE 'schema_migrations'")
            applied = set()
            if cursor.fetchone():
                cursor.execute('SELECT version FROM schema_migrations')
                applied = {row[0] for row in cursor.fetchall()}
            pending = [version for version, _ in MIGRATIONS if version not in applied]
            if pending:
                backup = backup_database()
                print(f'[Migration] Backup: {backup}; pending: {pending}')
                apply_migrations()
    finally:
        if acquired:
            with connection.cursor() as cursor:
                cursor.execute('SELECT RELEASE_LOCK(%s)', (lock,))
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backup-only", action="store_true")
    parser.add_argument(
        "--skip-backup",
        action="store_true",
        help="Only for a disposable development database",
    )
    args = parser.parse_args()

    if not args.skip_backup:
        backup = backup_database()
        print(f"Backup created: {backup}")
    if args.backup_only:
        return 0

    asyncio.run(ensure_tables_exist())
    applied = apply_migrations()
    if applied:
        print(f"Migrations applied: {', '.join(applied)}")
    else:
        print("Migrations already applied")
    return verify_schema_after_migration()


if __name__ == "__main__":
    raise SystemExit(main())
