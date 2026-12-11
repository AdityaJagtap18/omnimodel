import hashlib
import os
import re
import uuid
from pathlib import Path

from app.config import get_settings

settings = get_settings()

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class UnsafeFilenameError(ValueError):
    pass


def safe_server_filename(original_filename: str, extension: str) -> str:
    """
    Never trust an uploaded filename as a storage path. Generates a fresh,
    random, server-side name; the original name is kept only as metadata.
    """
    if "/" in original_filename or "\\" in original_filename or ".." in original_filename:
        raise UnsafeFilenameError("filename contains path separators or traversal sequences")
    return f"{uuid.uuid4()}.{extension.lstrip('.')}"


def resolve_storage_path(*parts: str) -> Path:
    """
    Build a path under STORAGE_ROOT and verify the result is still inside it
    (defense in depth against path traversal even if a caller passes a bad part).
    """
    root = Path(settings.storage_root).resolve()
    candidate = root.joinpath(*parts).resolve()
    if not str(candidate).startswith(str(root)):
        raise UnsafeFilenameError("resolved path escapes STORAGE_ROOT")
    return candidate


def save_bytes(category: str, entity_id: str, filename: str, data: bytes) -> str:
    """Writes data under STORAGE_ROOT/{category}/{entity_id}/{filename} and returns the storage URI (relative path)."""
    path = resolve_storage_path(category, entity_id, filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return str(Path(category) / entity_id / filename)


def delete_physical_file(storage_uri: str) -> None:
    """Used only by the async tombstone-cleanup worker — never called inside a request's DB transaction."""
    root = Path(settings.storage_root).resolve()
    path = (root / storage_uri).resolve()
    if not str(path).startswith(str(root)):
        raise UnsafeFilenameError("resolved path escapes STORAGE_ROOT")
    if path.exists():
        os.remove(path)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def human_size(size_bytes: int) -> str:
    size = float(size_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"
