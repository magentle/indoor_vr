"""Private, additive transfer of active demo rooms; never copies live sessions.

Run export on the source; import on the destination (dry-run by default).
SQL backups remain mandatory before --apply. Bundles contain account hashes.
"""
import argparse
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def safe_path(root, relative):
    part = PurePosixPath(relative)
    if part.is_absolute() or ".." in part.parts or "\\" in relative or ":" in relative:
        raise ValueError("Unsafe bundle asset path")
    path = root.joinpath(*part.parts).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("Asset escapes project root")
    return path


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def equivalent(left, right):
    if isinstance(left, (float, Decimal)) or isinstance(right, (float, Decimal)):
        if left is None or right is None:
            return left is right
        return math.isclose(float(left), float(right), rel_tol=1e-7, abs_tol=1e-6)
    return left == right


def export_bundle(engine, root, output):
    from sqlalchemy import MetaData, Table, select
    metadata = MetaData()
    tables = {name: Table(name, metadata, autoload_with=engine) for name in
              ("accounts", "scenes", "rooms", "vr_furniture", "layouts")}
    with engine.connect() as conn:
        rooms = [dict(row) for row in conn.execute(select(tables["rooms"]).where(
            tables["rooms"].c.is_active == True,
            tables["rooms"].c.scene_id.like("demo-%"))).mappings()]
        ids = [row["id"] for row in rooms]
        rows = {"rooms": rooms}
        for name in ("vr_furniture", "layouts"):
            rows[name] = [dict(row) for row in conn.execute(
                select(tables[name]).where(tables[name].c.room_id.in_(ids))).mappings()]
        scene_ids = {row["scene_id"] for row in rooms}
        rows["scenes"] = [dict(row) for row in conn.execute(select(tables["scenes"]).where(
            tables["scenes"].c.id.in_(scene_ids))).mappings()]
        owners = {row.get("created_by") for name in ("rooms", "layouts", "vr_furniture") for row in rows[name]} - {None, ""}
        rows["accounts"] = [dict(row) for row in conn.execute(select(tables["accounts"]).where(
            tables["accounts"].c.id.in_(owners))).mappings()]
        if owners - {row["id"] for row in rows["accounts"]}:
            raise RuntimeError("Missing referenced account; export aborted")
    assets = {}
    for scene in rows["scenes"]:
        for field in ("file_path", "model_path", "collision_path"):
            relative = (scene.get(field) or "").lstrip("/")
            if not relative:
                continue
            path = safe_path(root, relative)
            if path.is_file():
                assets[relative] = {"sha256": digest(path), "embedded": not relative.startswith("planner/public/")}
            elif field == "file_path" and scene["id"] != "demo-ai_empty_room":
                raise RuntimeError("Missing source room model: " + relative)
    # Preserve previously fetched campus furniture when the service is unavailable.
    for path in (root / "cache/furniture").rglob("*"):
        if path.is_file() and not path.is_symlink():
            relative = path.relative_to(root).as_posix()
            assets[relative] = {"sha256": digest(path), "embedded": True}
    payload = {"format": 1, "scope": "active-demo-rooms", "rows": rows, "assets": assets}
    def encode(value):
        if isinstance(value, Decimal):
            return str(value)
        return value.isoformat()
    manifest = json.dumps(payload, default=encode, ensure_ascii=False)
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", manifest)
        for relative, item in assets.items():
            if item["embedded"]:
                archive.write(safe_path(root, relative), "files/" + relative)
    print("Exported private bundle:", {key: len(value) for key, value in rows.items()}, "assets:", len(assets))


def import_bundle(engine, root, source, apply=False):
    from sqlalchemy import MetaData, Table, select, DateTime, Numeric, Float, or_
    with zipfile.ZipFile(source) as archive:
        payload = json.loads(archive.read("manifest.json"))
        if payload.get("format") != 1 or payload.get("scope") != "active-demo-rooms":
            raise ValueError("Unsupported bundle")
        allowed = {"accounts", "scenes", "rooms", "vr_furniture", "layouts"}
        if set(payload["rows"]) != allowed:
            raise ValueError("Unexpected tables")
        pending_files = []
        for relative, item in payload["assets"].items():
            if not relative.startswith(("planner/public/", "models/", "uploads/", "cache/furniture/")):
                raise ValueError("Unexpected asset location")
            dest = safe_path(root, relative)
            if dest.is_file():
                if digest(dest) != item["sha256"]:
                    raise RuntimeError("Asset conflict; will not overwrite " + relative)
            elif not item["embedded"]:
                raise RuntimeError("Bundled version asset missing: " + relative)
            else:
                raw = archive.read("files/" + relative)
                if hashlib.sha256(raw).hexdigest() != item["sha256"]:
                    raise ValueError("Asset checksum mismatch")
                pending_files.append((dest, raw))
        plans = []
        summary = {}
        with engine.begin() as conn:
            for name in ("accounts", "scenes", "rooms", "vr_furniture", "layouts"):
                table = Table(name, MetaData(), autoload_with=conn)
                key = "object_id" if name == "vr_furniture" else "id"
                added = skipped = 0
                for original in payload["rows"][name]:
                    row = dict(original)
                    if name == "vr_furniture":
                        row.pop("id", None)  # Destination owns its autoincrement sequence.
                    if set(row) - set(table.columns.keys()):
                        raise RuntimeError("Target schema is older; migrate it first")
                    for column in table.columns:
                        if isinstance(column.type, DateTime) and isinstance(row.get(column.name), str):
                            row[column.name] = datetime.fromisoformat(row[column.name])
                        elif isinstance(column.type, Numeric) and isinstance(row.get(column.name), str):
                            row[column.name] = float(row[column.name]) if isinstance(column.type, Float) else Decimal(row[column.name])
                    existing = conn.execute(select(table).where(table.c[key] == row[key])).mappings().first()
                    if existing:
                        if name == "scenes" and existing["is_system"] and row["is_system"]:
                            if existing["file_path"] != row["file_path"]:
                                raise RuntimeError("System scene version/path conflict")
                        else:
                            conflicts = [k for k, v in row.items() if k not in {"created_at", "updated_at"} and not equivalent(existing.get(k), v)]
                            if conflicts:
                                raise RuntimeError("Record conflict in " + name + " fields " + ",".join(conflicts) + "; no overwrite performed")
                        skipped += 1
                        continue
                    if name == "accounts":
                        conflict = conn.execute(select(table.c.id).where(or_(
                            table.c.username == row["username"], table.c.email == row["email"]))).first()
                        if conflict:
                            raise RuntimeError("Account identity conflict; manual review required")
                    plans.append((table, row))
                    added += 1
                summary[name] = {"add": added, "skip": skipped}
            if apply:
                # Assets are immutable additions. Copy before committing DB rows so a
                # filesystem failure cannot publish a room with a missing model.
                for dest, raw in pending_files:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with dest.open("xb") as stream:
                        stream.write(raw)
                for table, row in plans:
                    conn.execute(table.insert().values(**row))
        print("APPLIED" if apply else "DRY RUN", summary, "new assets:", len(pending_files))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("export", "import"))
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    from sqlalchemy import create_engine
    from app.config import settings, PROJECT_ROOT
    engine = create_engine(settings.db_url.replace("mysql+aiomysql:", "mysql+pymysql:"))
    try:
        if args.action == "export":
            export_bundle(engine, PROJECT_ROOT, args.bundle)
        else:
            import_bundle(engine, PROJECT_ROOT, args.bundle, args.apply)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
