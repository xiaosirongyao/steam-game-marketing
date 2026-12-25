from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select

from app.config import settings
from app.models import ContentPack, MediaArtifact, Post, PostVersion, PublishTask
from app.services.pipeline import (
    approve_pack,
    process_new_assets,
    publish_post,
    recover_stale_publishing,
)
from app.services.publishers import get_publisher
from app.services.publishers.buffer import BufferPublisher
from app.services.publishers.mock import MockPublisher
from app.services.review import approve_post, edit_post, reject_post
from app.services.state import pause
from app.utils import utcnow


def _seed(db):
    settings.assets_path.mkdir(parents=True, exist_ok=True)
    (settings.assets_path / "review_text.md").write_text(
        "- Perfect parries reflect bullets\n- Chain combos\n", encoding="utf-8"
    )
    process_new_assets(db)
    pack = db.scalar(select(ContentPack))
    assert pack is not None
    return pack


def test_mock_mode_forces_mock_even_with_live_configuration(monkeypatch):
    monkeypatch.setattr(settings, "mock_mode", True)
    monkeypatch.setattr(settings, "x_mode", "live")
    monkeypatch.setattr(settings, "enable_real_publishing", True)
    decision = get_publisher("x")
    assert isinstance(decision.publisher, MockPublisher)
    assert decision.requested_mode == "mock"


def test_fixed_version_required_and_task_is_reused(db):
    pack = _seed(db)
    x_post = next(p for p in pack.posts if p.platform == "x")
    refused = publish_post(db, x_post.id, "tester")
    assert refused["ok"] is False
    assert "未获批准" in refused["reason"]

    approve_pack(db, pack.id, "tester", "bulk approve")
    first = publish_post(db, x_post.id, "tester")
    assert first["ok"] is True
    assert first["task_id"]
    second = publish_post(db, x_post.id, "tester")
    assert second["ok"] is True
    assert second["task_id"] == first["task_id"]
    assert db.scalar(select(func.count(PublishTask.id))) == 1
    assert db.scalar(select(func.count(PostVersion.id))) == 3
    assert x_post.status == "published"

    outbox = Path(settings.outbox_path).rglob(f"x_post{x_post.id}_task*.json")
    files = list(outbox)
    assert len(files) == 1
    payload = json.loads(files[0].read_text(encoding="utf-8"))
    assert payload["task_id"] == first["task_id"]


def test_edit_invalidates_approval_and_requires_new_version(db):
    pack = _seed(db)
    post = next(p for p in pack.posts if p.platform == "x")
    approve_post(db, post.id, "tester", "first")
    version1 = db.scalar(
        select(PostVersion).where(PostVersion.post_id == post.id, PostVersion.is_approved)
    )
    assert version1 is not None
    before = version1.content_hash

    edited = edit_post(
        db, post.id, "tester",
        text="Edited copy that needs a new approval.",
        note="tone down the claim",
    )
    assert edited.is_approved is False
    assert post.status == "pending_approval"
    refused = publish_post(db, post.id, "tester")
    assert refused["ok"] is False
    assert "未获批准" in refused["reason"]

    approve_post(db, post.id, "tester", "second")
    approved = db.scalar(
        select(PostVersion).where(PostVersion.post_id == post.id, PostVersion.is_approved)
    )
    assert approved is not None
    assert approved.version > version1.version
    assert approved.content_hash != before
    result = publish_post(db, post.id, "tester")
    assert result["ok"] is True


def test_pause_blocks_task_creation(db):
    pack = _seed(db)
    approve_pack(db, pack.id, "tester")
    pause(db, True, "tester", "incident")
    result = publish_post(db, pack.posts[0].id, "tester")
    assert result["ok"] is False
    assert "暂停" in result["reason"]
    assert db.scalar(select(func.count(PublishTask.id))) == 0


def test_reject_post_prevents_publish(db):
    pack = _seed(db)
    post = pack.posts[0]
    approve_post(db, post.id, "tester", "ok")
    reject_post(db, post.id, "tester", "copy not acceptable")
    assert post.status == "rejected"
    result = publish_post(db, post.id, "tester")
    assert result["ok"] is False
    assert "状态" in result["reason"]


def test_buffer_validation_media_url_and_graphql_payload(monkeypatch):
    monkeypatch.setattr(settings, "mock_mode", False)
    monkeypatch.setattr(settings, "enable_real_publishing", True)
    monkeypatch.setattr(settings, "buffer_api_key", "test-key")
    monkeypatch.setattr(settings, "buffer_channel_x", "chan-x")
    monkeypatch.setattr(settings, "public_media_base_url", "")

    pack = ContentPack(title="t", status="approved")
    post = Post(
        pack_id=1, platform="x", title="t", variant_text="Hello from the pipeline.",
        status="approved", video_path="data/outputs/videos/pack_1/landscape.mp4",
        scheduled_at=utcnow() + timedelta(hours=1),
    )
    publisher = BufferPublisher("x")
    validation = publisher.validate(post, pack)
    assert validation.ok is False
    assert any("PUBLIC_MEDIA_BASE_URL" in e for e in validation.errors)

    removed = []
    def fake_graphql(query, variables=None):
        removed.append((query, variables))
        return {"createPost": {"post": {"id": "buf-post-1", "status": "scheduled"}}}
    monkeypatch.setattr(publisher, "_graphql", fake_graphql)
    post.video_path = None
    result = publisher.create_task(post, pack, task_id="task-fixed-1")
    assert result.ok is True
    assert result.external_id == "buf-post-1"
    assert result.status == "published"
    assert removed and "createPost" in removed[0][0]


def test_stale_publishing_is_failed_for_manual_review(db):
    pack = _seed(db)
    approve_pack(db, pack.id, "tester")
    post = pack.posts[0]
    post.status = "publishing"
    post.last_attempt_at = utcnow() - timedelta(minutes=30)
    task = PublishTask(
        task_id="stale-task-acceptance", post_id=post.id, version_id=1,
        platform=post.platform, adapter="mock", mode="mock", status="running",
        idempotency_key="stale-acceptance-key",
    )
    db.add(task)
    db.commit()
    assert recover_stale_publishing(db, older_than_minutes=10) == 1
    assert post.status == "failed"
    assert task.status == "failed"
    assert "人工" in (post.error or "")
