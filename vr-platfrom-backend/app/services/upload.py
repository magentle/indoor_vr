"""File upload validation and storage."""
import os
import re
import uuid
from app.config import settings

ALLOWED_EXTENSIONS = {
    ".obj", ".ply", ".stl", ".fbx",
    ".usd", ".usda", ".usdc", ".usdz",
    ".abc", ".glb", ".gltf", ".ifc",
    ".zip",
}


def validate_extension(filename: str) -> str:
    """Return the lowercase extension if allowed, or raise ValueError."""
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Invalid file type \"{ext}\". Allowed: "
            f"{', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )
    return ext


def validate_size(size: int) -> None:
    """Raise ValueError if file exceeds max size."""
    if size > settings.max_file_size:
        raise ValueError(
            f"File size ({size} bytes) exceeds maximum "
            f"({settings.max_file_size} bytes)"
        )


def sanitize_filename(filename: str) -> str:
    """Replace non-alphanumeric characters (except . _ -) with _."""
    return re.sub(r'[^a-zA-Z0-9._-]', '_', filename)


def save_upload(content: bytes, scene_id: str, original_filename: str) -> str:
    """Save uploaded file to uploads/ and return the stored path.

    Returns the path relative to project root (e.g. /uploads/<id>_<name>).
    """
    os.makedirs(settings.uploads_dir, exist_ok=True)
    safe_name = sanitize_filename(original_filename)
    stored_name = f"{scene_id}_{safe_name}"
    dest = os.path.join(settings.uploads_dir, stored_name)
    with open(dest, "wb") as f:
        f.write(content)
    return f"/uploads/{stored_name}"
