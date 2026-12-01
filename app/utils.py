import re
from pathlib import Path
from typing import Optional

from app.config import BASE_DIR, settings


def normalize_phone(raw: str) -> str:
    """Normalise Nigerian phone numbers so 0801..., +234801... and 234801... compare equal."""
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("234") and len(digits) == 13:
        digits = "0" + digits[3:]
    elif len(digits) == 10 and not digits.startswith("0"):
        digits = "0" + digits
    return digits


def sniff_mime(head: bytes) -> Optional[str]:
    """Identify an upload by its first bytes (never trust the client's filename/content type)."""
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head.startswith(b"%PDF"):
        return "application/pdf"
    return None


EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}


def stored_path(path: Path) -> str:
    """Path as stored in the DB: relative to the project folder when possible."""
    try:
        return path.resolve().relative_to(BASE_DIR).as_posix()
    except ValueError:
        return str(path.resolve())


def resolve_upload_path(stored: str) -> Optional[Path]:
    """Turn a stored path into a real file, only if it sits inside the uploads folder."""
    if not stored:
        return None
    p = Path(stored)
    p = (p if p.is_absolute() else BASE_DIR / p).resolve()
    root = settings.uploads_root
    try:
        p.relative_to(root)
    except ValueError:
        return None
    return p if p.is_file() else None
