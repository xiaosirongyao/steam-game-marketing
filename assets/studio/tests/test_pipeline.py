from __future__ import annotations

from pathlib import Path

from sqlalchemy import select

from app.config import settings
from app.models import ContentPack, Post
from app.services.pipeline import (
    approve_pack,
    process_new_assets,
    publish_now,
    publish_post,
)
from app.services.state import pause


def _seed_asset() -> None:
    settings.assets_path.mkdir(parents=True, exist_ok=True)
    (settings.assets_path / "demo.md").write_text(
        "- Perfect parries reflect enemy bullets back for massive damage\n"
        "- Chain overdrive combos across six neon districts\n",
        encoding="utf-8",
    )


def test_pipeline_creates_pending_pack_and_posts(db):
    _seed_asset()
    result = process_new_assets(db)
    assert len(result["generated_packs"]) == 1
    pack = db.scalar(select(ContentPack))
    assert pack is not None
    assert pack.status == "pending_review"
    assert len(pack.posts) == 3
    assert {p.status for p in pack.posts} == {"pending_approval"}
    assert all(p.tracking_url and "utm_source=" in p.tracking_url for p in pack.posts)
    x_text = next(p.variant_text for p in pack.posts if p.platform == "x")
    assert len(x_text) <= 280


def test_pipeline_deduplicates_same_asset(db):
    _seed_asset()
    first = process_new_assets(db)
    second = process_new_assets(db)
    assert len(first["generated_packs"]) == 1
    assert second["scan"]["new_assets"] == 0
    assert second["generated_packs"] == []
    assert len(db.scalars(select(ContentPack)).all()) == 1


def test_publication_requires_approval(db):
    _seed_asset()
    process_new_assets(db)
    pack = db.scalar(select(ContentPack))
    x_post = next(p for p in pack.posts if p.platform == "x")

    refused = publish_post(db, x_post.id, "tester")
    assert refused["ok"] is False
    assert "未获批准" in refused["reason"]

    approved = approve_pack(db, pack.id, "tester", "checked facts")
    assert approved["posts"] == 3
    assert pack.status == "approved"

    result = publish_post(db, x_post.id, "tester")
    assert result["ok"] is True
    assert x_post.status == "published"
    assert x_post.external_id and x_post.external_id.startswith("mock-x-")
    assert Path(settings.outbox_path).exists()
    assert list(Path(settings.outbox_path).rglob("x_post*.json"))

    again = publish_post(db, x_post.id, "tester")
    assert again["ok"] is True
    assert "跳过" in again["reason"]


def test_pause_blocks_all_publishing(db):
    _seed_asset()
    process_new_assets(db)
    pack = db.scalar(select(ContentPack))
    approve_pack(db, pack.id, "tester")
    pause(db, True, "tester", "incident")
    post = next(p for p in pack.posts if p.platform == "x")
    result = publish_post(db, post.id, "tester")
    assert result["ok"] is False
    assert "暂停" in result["reason"]
    assert post.status == "approved"


def test_live_adapter_without_credentials_fails_safe(db, monkeypatch):
    _seed_asset()
    process_new_assets(db)
    pack = db.scalar(select(ContentPack))
    approve_pack(db, pack.id, "tester")
    monkeypatch.setattr(settings, "mock_mode", False)
    monkeypatch.setattr(settings, "x_mode", "live")
    monkeypatch.setattr(settings, "enable_real_publishing", False)
    post = next(p for p in pack.posts if p.platform == "x")
    result = publish_post(db, post.id, "tester")
    assert result["ok"] is False
    assert post.status in {"approved", "failed"}
    assert "ENABLE_REAL_PUBLISHING" in (post.error or "")
