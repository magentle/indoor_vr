"""Guard the seam between ``create_all`` and the hand-written SQL in migrations.

Why this exists
---------------
``Base.metadata.create_all()`` turns ``Column(..., default=X, nullable=False)``
into a column that is ``NOT NULL`` but has *no* database-side ``DEFAULT``: the
``default=`` argument is applied by the Python layer only. Any raw SQL
``INSERT`` written in ``scripts/migrate.py`` that omits such a column is then
rejected by MySQL strict mode with error 1364 ("Field 'x' doesn't have a default
value") -- and because migrations run during startup, a *fresh* deployment can
never finish its first boot.

That is exactly what happened with ``rooms.demo_furniture_initialized``. It went
unnoticed for as long as it did because every existing database had the column
added by migration 004 with an explicit ``DEFAULT FALSE``, and pytest builds its
schema on sqlite through ``create_all`` without ever running the migrations.

The fix for that bug was ``server_default=text("0")``. This module makes sure the
whole class of bug cannot come back: for every table touched by a raw ``INSERT``,
each ``NOT NULL`` column without a server default must be listed explicitly.

Kept deliberately static (no MySQL, no sqlite) so it runs everywhere for free.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = BACKEND_ROOT / "app" / "models"
MIGRATE_PY = BACKEND_ROOT / "scripts" / "migrate.py"

#: ``INSERT INTO <table> (<col>, <col>, ...)`` - spans lines, allows backticks.
INSERT_RE = re.compile(
    r"INSERT\s+INTO\s+`?([A-Za-z_]\w*)`?\s*\(([^)]*)\)",
    re.IGNORECASE | re.DOTALL,
)


@dataclass(frozen=True)
class OrmColumn:
    """A column as declared on the ORM model."""

    table: str
    name: str  # database column name, never the Python attribute name
    nullable: bool
    has_server_default: bool
    primary_key: bool

    @property
    def needs_value_in_raw_insert(self) -> bool:
        """True when omitting this column from an INSERT would fail on MySQL."""
        return not self.nullable and not self.has_server_default and not self.primary_key


def _keyword(call: ast.Call, key: str) -> ast.keyword | None:
    for kw in call.keywords:
        if kw.arg == key:
            return kw
    return None


def _parse_column(table: str, attr_name: str, call: ast.Call) -> OrmColumn:
    """Read one ``Column(...)`` call.

    The first positional argument may be the *database* column name, as in
    ``metadata_ = Column("metadata", JSON)``. Resolving the attribute name
    instead would invent a phantom column, so the string argument wins when
    present.
    """
    name = attr_name
    if call.args and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str):
        name = call.args[0].value

    nullable_kw = _keyword(call, "nullable")
    nullable = True
    if nullable_kw is not None:
        nullable = bool(getattr(nullable_kw.value, "value", True))

    return OrmColumn(
        table=table,
        name=name,
        nullable=nullable,
        has_server_default=_keyword(call, "server_default") is not None,
        primary_key=_keyword(call, "primary_key") is not None,
    )


def orm_columns() -> dict[str, list[OrmColumn]]:
    """Map ``__tablename__`` -> declared columns, for every model module."""
    tables: dict[str, list[OrmColumn]] = {}
    for path in sorted(MODELS_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            table = None
            columns: list[OrmColumn] = []
            for stmt in node.body:
                if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1:
                    continue
                target = stmt.targets[0]
                if not isinstance(target, ast.Name):
                    continue
                if target.id == "__tablename__" and isinstance(stmt.value, ast.Constant):
                    table = stmt.value.value
                    continue
                if not isinstance(stmt.value, ast.Call):
                    continue
                func = stmt.value.func
                if isinstance(func, ast.Name) and func.id == "Column":
                    columns.append(_parse_column(table or "?", target.id, stmt.value))
            if table:
                tables[table] = columns
    return tables


def raw_inserts() -> list[tuple[str, set[str]]]:
    """Every raw ``INSERT INTO t (...)`` in the migration script."""
    source = MIGRATE_PY.read_text(encoding="utf-8")
    found = []
    for match in INSERT_RE.finditer(source):
        table = match.group(1).lower()
        cols = {
            part.strip().strip("`").strip().lower()
            for part in match.group(2).split(",")
            if part.strip()
        }
        found.append((table, cols))
    return found


def test_models_are_parsed():
    """The AST walker must actually find the models; otherwise everything below passes vacuously."""
    tables = orm_columns()
    assert {"rooms", "scenes", "accounts", "layouts"} <= set(tables), sorted(tables)
    for table, columns in tables.items():
        assert columns, f"no columns parsed for table {table}"


def test_database_column_name_wins_over_attribute_name():
    """``Scene.metadata_ = Column("metadata", ...)`` must resolve to ``metadata``."""
    names = {c.name for c in orm_columns()["scenes"]}
    assert "metadata" in names
    assert "metadata_" not in names


def test_insert_statements_are_parsed():
    """At least one INSERT must be found, so the contract check is not a no-op."""
    inserts = raw_inserts()
    assert inserts, "no INSERT INTO statement found in scripts/migrate.py"
    assert "rooms" in {t for t, _ in inserts}


def test_raw_inserts_cover_every_required_column():
    """Every NOT NULL column without a server default must appear in the INSERT.

    Failure message names the exact pair, because the symptom in production is a
    cryptic 1364 raised from deep inside startup.
    """
    orm = orm_columns()
    offenders: list[str] = []
    checked = 0
    for table, columns in raw_inserts():
        model = orm.get(table)
        if model is None:  # e.g. schema_migrations, a bookkeeping table
            continue
        required = {c.name for c in model if c.needs_value_in_raw_insert}
        missing = sorted(required - columns)
        checked += 1
        if missing:
            offenders.append(
                f"{table}: INSERT omits {missing} "
                f"(add the column, or give the ORM column a server_default)"
            )
    assert checked, "no INSERT targeted an ORM table"
    assert not offenders, "\n".join(offenders)


def test_regression_rooms_demo_furniture_flag_is_satisfiable():
    """Pin the concrete bug: this column must be either defaulted or inserted.

    Duplicates the generic contract on purpose - this is the one that actually
    broke a fresh deployment, so it gets a name that explains itself.
    """
    column = next(
        c for c in orm_columns()["rooms"] if c.name == "demo_furniture_initialized"
    )
    if column.has_server_default:
        return
    inserted = {col for table, cols in raw_inserts() if table == "rooms" for col in cols}
    assert "demo_furniture_initialized" in inserted, (
        "rooms.demo_furniture_initialized is NOT NULL with only a Python-side default, "
        "and migration 001 inserts the legacy room without it -> MySQL 1364 on a fresh "
        "database. Restore server_default=text('0') on the column."
    )
