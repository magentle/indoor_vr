"""Startup schema guard: fail fast when the database lags behind the ORM.

Why this exists
---------------
``Base.metadata.create_all`` only creates **missing tables**; it never adds a
column to a table that already exists.  A database that is behind the ORM
therefore starts perfectly happily and only explodes later, deep inside a
business path, with a driver error such as::

    (1054, "Unknown column 'rooms.demo_furniture_initialized'")

When that first hit in production (2026-10: ``app/models/room.py`` gained
``demo_furniture_initialized`` and ``scripts/migrate.py`` gained migration
``004``, but nobody ran the migration), the symptom surfaced as a *WebSocket*
query failing, so it looked like a real-time problem while the true root cause
was "the model changed and the migration was never applied".

This module turns that late, misleading failure into an early, actionable one:
it compares the ORM metadata against the live database **once, at startup**, and
refuses to boot when a declared table or column is absent.  The chosen semantic
is deliberately blunt — *better the backend never comes up than comes up and
fails on a business path*.

Importing this module has **no side effects** (it does not touch the database);
all I/O happens inside the coroutine.
"""
from __future__ import annotations

import os

from sqlalchemy import inspect

# The launcher uses the same guarded migration as startup.
FIX_COMMAND = "python start.py db migrate"

# Escape hatch for local development; read directly from the environment so the
# key never has to be declared in Settings (an unknown key in .env would trip
# pydantic-settings' extra_forbidden and crash the process at import time).
SKIP_ENV_VAR = "SKIP_SCHEMA_CHECK"

# Values that disable the guard.  "1" is the documented one; the rest are the
# usual truthy spellings, accepted case-insensitively.
_SKIP_TRUTHY = frozenset({"1", "true", "yes", "on"})

# Best-effort hint mapping a missing ORM column to the migration that adds it.
# It is a convenience only: a bad hint must never change the verdict, and an
# unmapped column simply produces no hint.
_KNOWN_COLUMN_MIGRATIONS = {
    "rooms.is_system": "001_room_scoped_collaboration",
    "vr_furniture.room_id": "001_room_scoped_collaboration",
    "vr_furniture.created_by": "001_room_scoped_collaboration",
    "vr_users.account_id": "001_room_scoped_collaboration",
    "vr_users.username": "001_room_scoped_collaboration",
    "vr_users.client_type": "001_room_scoped_collaboration",
    "vr_users.room_id": "001_room_scoped_collaboration",
    "scenes.is_system": "002_system_demo_scenes",
    "rooms.demo_furniture_initialized": "004_demo_furniture_compatibility",
    "rooms.room_width": "005_ai_blank_room_dimensions",
    "rooms.room_depth": "005_ai_blank_room_dimensions",
    "rooms.room_height": "005_ai_blank_room_dimensions",
}


class SchemaMismatchError(RuntimeError):
    """Raised when the live database is missing a table/column the ORM declares."""


def schema_check_disabled() -> bool:
    """True when ``SKIP_SCHEMA_CHECK`` asks the guard to stand down."""
    return os.getenv(SKIP_ENV_VAR, "").strip().lower() in _SKIP_TRUTHY


def declared_schema() -> dict[str, set[str]]:
    """ORM-declared ``table -> {database column names}``.

    Uses ``column.name`` (SQLAlchemy's *database* column name), never the model
    attribute name.  ``Scene.metadata_`` is declared as ``Column("metadata",
    ...)``, so a check keyed on the attribute would invent a phantom missing
    column ``metadata_`` and turn the whole guard into a liability.
    """
    import app.models  # noqa: F401 - register every table
    from app.database import Base

    return {
        table.name: {column.name for column in table.columns}
        for table in Base.metadata.tables.values()
    }


async def verify_schema(engine) -> list[str]:
    """Compare the live schema against the ORM metadata.

    Returns the list of **missing** items (empty means the schema is current):

    * ``missing table: <table>`` when an ORM table does not exist at all;
    * ``<table>.<column>`` when an existing table lacks an ORM column.

    Columns that exist in the database but not in the ORM are **not** errors —
    the database being ahead of the code is normal during a rollback or a
    partially applied migration.  They are summarised in one informational line
    and never affect the result.
    """
    declared = declared_schema()

    def _collect(sync_connection) -> tuple[list[str], int]:
        inspector = inspect(sync_connection)
        existing_tables = set(inspector.get_table_names())
        missing: list[str] = []
        extra_columns = 0
        for table_name in sorted(declared):
            expected_columns = declared[table_name]
            if table_name not in existing_tables:
                missing.append(f"missing table: {table_name}")
                continue  # a missing table is reported once, not per column
            actual_columns = {
                column["name"] for column in inspector.get_columns(table_name)
            }
            for column_name in sorted(expected_columns):
                if column_name not in actual_columns:
                    missing.append(f"{table_name}.{column_name}")
            extra_columns += len(actual_columns - expected_columns)
        return missing, extra_columns

    async with engine.connect() as connection:
        missing, extra_columns = await connection.run_sync(_collect)

    if extra_columns:
        print(
            f"[Schema] note: {extra_columns} extra column(s) in the database "
            f"beyond the ORM (database ahead of code — not an error)."
        )
    return missing


def format_report(missing: list[str], fix_command: bool = True) -> str:
    """Build the human-readable, copy-pasteable diagnosis for ``missing``.

    ``fix_command=False`` omits the migration command from the remediation. That
    is for the post-migration check: telling an operator
    to re-run the migration that just finished is circular and misleads.  The
    default (``True``) preserves the wording used by the startup guard and
    ``scripts/check_schema.py``.
    """
    missing_tables = [entry for entry in missing if entry.startswith("missing table: ")]
    missing_columns = [
        entry for entry in missing if not entry.startswith("missing table: ")
    ]

    lines = [
        "Database schema is out of date — the backend refuses to start.",
        "",
        "Root cause: Base.metadata.create_all only creates *missing tables*; it",
        "never adds a column to an existing table. A model changed without its",
        "migration being applied, so the ORM declares tables/columns the live",
        "database does not have yet.",
        "",
    ]
    if missing_tables:
        lines.append(f"Missing table(s) ({len(missing_tables)}):")
        lines.extend(
            f"  - {entry.split(': ', 1)[1]}" for entry in missing_tables
        )
    if missing_columns:
        lines.append(f"Missing column(s) ({len(missing_columns)}):")
        lines.extend(f"  - {entry}" for entry in missing_columns)

    hints = sorted(
        {
            _KNOWN_COLUMN_MIGRATIONS[entry]
            for entry in missing
            if entry in _KNOWN_COLUMN_MIGRATIONS
        }
    )
    if hints:
        lines.append("")
        lines.append("Likely unapplied migration(s): " + ", ".join(hints))

    if fix_command:
        lines.extend(
            [
                "",
                "Fix (stop the service first; pending migrations require a backup):",
                f"  {FIX_COMMAND}",
                "",
                f"To start anyway (development only): set {SKIP_ENV_VAR}=1",
            ]
        )
    else:
        lines.extend(
            [
                "",
                "The migration script has already run, yet the schema is still",
                "incomplete. That means an ORM table/column is declared but no",
                "migration creates it (typically a new model column whose",
                "migration entry was never written). Add a migration for it in",
                "scripts/migrate.py — re-running the existing ones will not help.",
            ]
        )
    return "\n".join(lines)


async def ensure_schema_current(engine) -> None:
    """Startup entry point: skip, verify, then raise or report success.

    Raises ``SchemaMismatchError`` (carrying ``format_report``'s text) when the
    database is missing declared objects, so an ASGI server's lifespan startup
    fails with a clear reason instead of booting into a broken state.
    """
    if schema_check_disabled():
        print(f"[Schema] verification skipped ({SKIP_ENV_VAR}=1)")
        return

    missing = await verify_schema(engine)
    if missing:
        raise SchemaMismatchError(format_report(missing))

    declared = declared_schema()
    print(
        f"[Schema] {len(declared)} tables OK "
        f"({sum(len(columns) for columns in declared.values())} columns)"
    )
