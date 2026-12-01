"""Startup schema guard tests — the fail-fast checks must never cry wolf.

Every assertion drives real behaviour: a real SQLite database is created and
really inspected (no ``inspect``/comparison logic is mocked).  The two
"must pass" cases (fresh database, extra database column) exist because a guard
that false-positives is worse than no guard at all: it would block every boot.

Each test is a single coroutine run by pytest-asyncio (``asyncio_mode = auto``)
and disposes its engine **inside that same event loop**.  Spreading one test
over several ``asyncio.run`` calls leaves aiosqlite's worker thread to clean up
after its loop is already closed, which surfaces as a
``PytestUnhandledThreadExceptionWarning: RuntimeError: Event loop is closed``.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401 - register every table
from app.database import Base
from app.schema_guard import (
    SKIP_ENV_VAR,
    SchemaMismatchError,
    ensure_schema_current,
    format_report,
    schema_check_disabled,
    verify_schema,
)


def _engine(tmp_path: Path, name: str) -> AsyncEngine:
    return create_async_engine(f"sqlite+aiosqlite:///{tmp_path / name}", poolclass=NullPool)


async def _create_all(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)


async def _execute(engine: AsyncEngine, statement: str) -> None:
    async with engine.begin() as connection:
        await connection.execute(text(statement))


async def test_fresh_database_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The core anti-false-positive case: a freshly created schema is clean."""
    monkeypatch.delenv(SKIP_ENV_VAR, raising=False)
    engine = _engine(tmp_path, "fresh.sqlite3")
    try:
        await _create_all(engine)
        assert await verify_schema(engine) == []
        # The startup entry point must not raise either.
        await ensure_schema_current(engine)
    finally:
        await engine.dispose()


async def test_missing_column_raises_with_actionable_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(SKIP_ENV_VAR, raising=False)
    engine = _engine(tmp_path, "missing_column.sqlite3")
    try:
        await _create_all(engine)
        # `name` carries no index, so SQLite can drop it cleanly.
        await _execute(engine, "ALTER TABLE rooms DROP COLUMN name")

        with pytest.raises(SchemaMismatchError) as excinfo:
            await ensure_schema_current(engine)

        message = str(excinfo.value)
        assert "rooms.name" in message
        assert "python start.py db migrate" in message
    finally:
        await engine.dispose()


async def test_missing_table_is_reported(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "missing_table.sqlite3")
    try:
        await _create_all(engine)
        await _execute(engine, "DROP TABLE layouts")

        missing = await verify_schema(engine)
        assert "missing table: layouts" in missing
        # A missing table is reported once; its columns are not enumerated.
        assert not any(entry.startswith("layouts.") for entry in missing)
    finally:
        await engine.dispose()


async def test_extra_database_column_is_not_an_error(tmp_path: Path) -> None:
    """A database ahead of the code (rollback in progress) is not a failure."""
    engine = _engine(tmp_path, "extra_column.sqlite3")
    try:
        await _create_all(engine)
        await _execute(engine, "ALTER TABLE rooms ADD COLUMN legacy_marker VARCHAR(8)")

        assert await verify_schema(engine) == []
    finally:
        await engine.dispose()


async def test_skip_env_var_bypasses_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = _engine(tmp_path, "skip.sqlite3")
    try:
        await _create_all(engine)
        await _execute(engine, "DROP TABLE layouts")  # a genuinely broken database

        monkeypatch.setenv(SKIP_ENV_VAR, "1")
        assert schema_check_disabled() is True
        # Would raise SchemaMismatchError without the escape hatch.
        await ensure_schema_current(engine)
    finally:
        await engine.dispose()


async def test_regression_missing_demo_furniture_initialized_column(tmp_path: Path) -> None:
    """Guardrail for the 2026-10 incident.

    ``app/models/room.py`` gained ``demo_furniture_initialized`` and
    ``scripts/migrate.py`` gained migration ``004``, but the migration was never
    applied.  Because ``create_all`` never alters existing tables, the stale
    database booted fine and only failed later, deep inside the WebSocket room
    query, with ``(1054, "Unknown column 'rooms.demo_furniture_initialized'")``.
    The guard must name this exact column.
    """
    engine = _engine(tmp_path, "stale_room.sqlite3")
    try:
        await _create_all(engine)
        await _execute(engine, "ALTER TABLE rooms DROP COLUMN demo_furniture_initialized")

        missing = await verify_schema(engine)
        assert "rooms.demo_furniture_initialized" in missing

        with pytest.raises(SchemaMismatchError) as excinfo:
            await ensure_schema_current(engine)
        message = str(excinfo.value)
        assert "rooms.demo_furniture_initialized" in message
        assert "004_demo_furniture_compatibility" in message
        assert "python start.py db migrate" in message
    finally:
        await engine.dispose()


async def test_scene_metadata_column_is_not_a_false_positive(tmp_path: Path) -> None:
    """``Scene.metadata_`` maps to DB column ``metadata``.

    Comparing attribute names instead of ``column.name`` would report a phantom
    ``scenes.metadata_`` and wrongly block startup; this pins that down.
    """
    engine = _engine(tmp_path, "metadata.sqlite3")
    try:
        await _create_all(engine)
        missing = await verify_schema(engine)
        assert missing == []
        assert not any("metadata_" in entry for entry in missing)
    finally:
        await engine.dispose()


def test_format_report_lists_objects_and_fix_command() -> None:
    report = format_report(["missing table: layouts", "rooms.demo_furniture_initialized"])
    assert "layouts" in report
    assert "rooms.demo_furniture_initialized" in report
    assert "004_demo_furniture_compatibility" in report
    assert "python start.py db migrate" in report
    assert SKIP_ENV_VAR in report


def test_format_report_can_omit_the_self_referential_fix_command() -> None:
    """Inside scripts/migrate.py, telling the operator to run migrate.py again
    would be circular; ``fix_command=False`` swaps in the real explanation."""
    report = format_report(["rooms.ghost_column"], fix_command=False)
    assert "rooms.ghost_column" in report
    assert "python start.py db migrate" not in report
    assert "already run" in report.lower()
