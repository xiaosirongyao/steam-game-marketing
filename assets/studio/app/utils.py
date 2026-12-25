from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any

_UNSAFE_SLUG = re.compile(r"[^a-z0-9]+")


def utcnow() -> datetime:
    """Naive UTC timestamp, stored consistently across SQLite and PostgreSQL."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(dt: datetime | None) -> str | None:
    return dt.replace(microsecond=0).isoformat() + "Z" if dt else None


def slugify(value: str, fallback: str = "game") -> str:
    text = _UNSAFE_SLUG.sub("-", (value or "").lower()).strip("-")
    return text[:60] or fallback


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def sha256_file(path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def truncate(value: str | None, limit: int) -> str:
    text = (value or "").strip()
    return text if len(text) <= limit else text[: max(0, limit - 1)].rstrip() + "…"


def mask_secret(value: str | None) -> str:
    if not value:
        return "(未配置)"
    if len(value) <= 8:
        return "***"
    return f"{value[:3]}***{value[-2:]}"
