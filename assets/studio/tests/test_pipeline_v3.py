from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.config import settings
from app.models import Asset, ContentPack, MediaArtifact, Post
from app.services.media import ffmpeg_bin, run
from app.services.pipeline import approve_pack, process_new_assets, publish_post
from app.services.video import resolve_media_path
from app.services.vision import VisionCapabilityError, VisionResult


def _fake_vision() -> VisionResult:
    return VisionResult(
        provider="ollama",
        model="qwen2.5vl:3b",
        vision_capable=True,
        simulated=False,
        synthetic_asset=False,
        status="completed",
        summary="A blue player character crosses a neon platform while three floating shapes move.",
        visible_elements=["blue player character", "neon platform", "floating shapes"],
        ui_text=["SCORE 1200"],
        actions=["player moves right", "shapes drift upward"],
        visual_style=["neon", "pixel art"],
        highlight_candidates=[
            {"reason": "Player dashes across a neon platform", "source": "vision"},
            {"reason": "Score counter visibly increases", "source": "vision"},
        ],
        do_not_claim=["Do not claim enemies or bosses not visible in the frames."],
        wishlist_angle="Fast, readable movement is the hook.",
        frames=[],
        raw={"description": "fake visual analysis for tests"},
    )


@pytest.fixture()
def test_video(db):
    video = settings.assets_path / "phase3_test_clip.mp4"
    proc = run(
        [
            ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=3",
            "-f", "lavfi", "-i", "sine=frequency=600:sample_rate=48000:duration=3",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(video),
        ],
        timeout=90,
    )
    if proc.returncode != 0:
        pytest.skip("FFmpeg unavailable")
    return video


def test_vision_pipeline_produces_pending_review_and_artifacts(
    db, test_video, monkeypatch
):
    import app.services.pipeline as pipeline_mod

    monkeypatch.setattr(pipeline_mod, "analyze_asset", lambda *a, **k: _fake_vision())
    monkeypatch.setattr(settings, "auto_build_videos", True)
    monkeypatch.setattr(settings, "max_short_video_seconds", 3)

    result = process_new_assets(db)
    assert len(result["generated_packs"]) == 1
    pack = db.scalar(select(ContentPack))
    assert pack is not None
    assert pack.status == "pending_review"
    assert len(pack.posts) == 3
    assert any("dashes across a neon platform" in h for h in pack.highlights)
    assert "blue player character" in pack.body
    for post in pack.posts:
        assert post.status == "pending_approval"
        assert post.tracking_url and "utm_source=" in post.tracking_url

    artifacts = db.scalars(
        select(MediaArtifact).where(MediaArtifact.pack_id == pack.id)
    ).all()
    kinds = {a.kind for a in artifacts}
    assert {"keyframe", "preview", "thumbnail", "cover_vertical", "cover_horizontal",
            "cut", "captions", "copy_json"} <= kinds
    for artifact in artifacts:
        assert resolve_media_path(artifact.path).exists(), artifact.path

    copy_path = settings.content_path / f"pack_{pack.id}.json"
    assert copy_path.exists()
    payload = json.loads(copy_path.read_text(encoding="utf-8"))
    assert payload["status"] == "pending_review"
    assert payload["ai"]["vision"]["model"] == "qwen2.5vl:3b"
    assert payload["ai"]["vision"]["vision_capable"] is True
    assert len(payload["posts"]) == 3
    assert payload["covers"]["vertical"]
    assert "blue player character" in payload["ai"]["vision"]["summary"]

    approved = approve_pack(db, pack.id, "tester", "reviewed visual facts")
    assert approved["posts"] == 3
    x_post = next(p for p in pack.posts if p.platform == "x")
    published = publish_post(db, x_post.id, "tester")
    assert published["ok"] is True
    assert x_post.status == "published"


def test_vision_refusal_prevents_fabricated_content(db, monkeypatch):
    import app.services.pipeline as pipeline_mod

    image = settings.assets_path / "phase3_still.png"
    proc = run(
        [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc2=size=640x360", "-frames:v", "1", str(image)],
        timeout=60,
    )
    if proc.returncode != 0:
        pytest.skip("FFmpeg unavailable")

    def refuse(*args, **kwargs):
        raise VisionCapabilityError("model is text-only; refusing to invent visuals")

    monkeypatch.setattr(pipeline_mod, "analyze_asset", refuse)
    result = process_new_assets(db)
    assert result["generated_packs"] == []
    assert len(result["failed_assets"]) == 1
    assert db.scalar(select(func.count(ContentPack.id))) == 0
    asset = db.scalar(select(Asset))
    assert asset is not None
    assert asset.status == "failed"
    assert "text-only" in (asset.error or "")


def test_real_vision_result_is_preserved_in_copy(db, test_video, monkeypatch):
    import app.services.pipeline as pipeline_mod

    vision = _fake_vision()
    vision.simulated = True
    vision.synthetic_asset = True
    monkeypatch.setattr(pipeline_mod, "analyze_asset", lambda *a, **k: vision)
    monkeypatch.setattr(settings, "auto_build_videos", False)
    process_new_assets(db)
    pack = db.scalar(select(ContentPack))
    assert pack is not None
    assert pack.status == "pending_review"
    assert "[SIMULATED TEST]" in pack.title
    assert "SIMULATED" in pack.compliance_notes
    assert db.scalar(select(func.count(Post.id))) == 3
