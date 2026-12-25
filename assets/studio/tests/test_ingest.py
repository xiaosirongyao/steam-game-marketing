from __future__ import annotations

from sqlalchemy import func, select

from app.config import settings
from app.models import Asset
from app.services.ingest import scan_assets


def test_scan_deduplicates_by_content(db):
    path = settings.assets_path / "clip.md"
    path.write_text("- Fast parry combos with a clean risk reward loop", encoding="utf-8")

    first = scan_assets(db)
    second = scan_assets(db)
    assert first["new_assets"] == 1
    assert second["new_assets"] == 0
    assert second["skipped_duplicates"] >= 1
    assert db.scalar(select(func.count(Asset.id))) == 1

    path.write_text("- A different devlog about boss design", encoding="utf-8")
    third = scan_assets(db)
    assert third["new_assets"] == 1
    assert db.scalar(select(func.count(Asset.id))) == 2


def test_scan_ignores_unsupported_files(db):
    (settings.assets_path / "notes.psd").write_bytes(b"not-supported")
    (settings.assets_path / ".hidden.md").write_text("ignore me", encoding="utf-8")
    result = scan_assets(db)
    assert result["new_assets"] == 0
    assert db.scalar(select(func.count(Asset.id))) == 0
