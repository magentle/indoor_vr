"""Standalone schema check — verify the live database matches the ORM.

Runs ``app.schema_guard`` without starting the web server, so it can be wired
into a deploy step or a health gate::

    .\\.venv\\Scripts\\python.exe scripts\\check_schema.py

Exit codes
    0  the database contains every table/column the ORM declares
    1  it does not, or the database could not be reached

Failure output is a single readable line (never a bare traceback), matching the
style of ``scripts/build_demo_furniture_manifest.py --check``.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


async def _inspect() -> list[str]:
    """Open the app engine, verify, and always dispose it."""
    from app.database import engine
    from app.schema_guard import verify_schema

    try:
        return await verify_schema(engine)
    finally:
        await engine.dispose()


def main() -> int:
    from app.schema_guard import format_report

    try:
        missing = asyncio.run(_inspect())
    except Exception as exc:  # noqa: BLE001 - one readable line, no traceback
        print(
            f"schema check FAILED: cannot inspect the database "
            f"({type(exc).__name__}: {exc})",
            file=sys.stderr,
        )
        return 1

    if not missing:
        print("schema check OK: database matches the ORM")
        return 0

    print(format_report(missing), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
