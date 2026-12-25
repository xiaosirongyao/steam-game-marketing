from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import select

from app.config import settings
from app.models import Asset, ContentPack, MediaArtifact
from app.services.highlight import build_highlight_master
from app.services.ingest import scan_assets
from app.services.media import ffmpeg_bin, probe_media, run
from app.services.pipeline import process_new_assets
from app.services.video import resolve_media_path


@pytest.fixture()
def long_video(db):
    dest = settings.assets_path / "highlight_source.mp4"
    proc = run(
        [
            ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=12",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=12",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(dest),
        ],
        timeout=120,
    )
    if proc.returncode != 0:
        pytest.skip("FFmpeg unavailable")
    scan_assets(db, trigger="test")
    row = db.scalar(select(Asset).where(Asset.filename == dest.name))
    assert row is not None
    return row


def test_highlight_master_cuts_and_concatenates(long_video, monkeypatch):
    monkeypatch.setattr(settings, "highlight_clip_seconds", 3)
    monkeypatch.setattr(settings, "highlight_max_clips", 2)
    info = build_highlight_master(long_video, clip_seconds=3, max_clips=2)
    assert info is not None
    assert len(info["segments"]) == 2
    path = resolve_media_path(info["path"])
    assert path and path.exists()
    probe = probe_media(path)
    assert 5 <= (probe.get("duration") or 0) <= 8
    assert info["selection"].startswith("scene_boundary")


def test_pipeline_uses_highlight_master(db, long_video, monkeypatch):
    monkeypatch.setattr(settings, "auto_highlight", True)
    monkeypatch.setattr(settings, "highlight_min_source_seconds", 5)
    monkeypatch.setattr(settings, "highlight_clip_seconds", 3)
    monkeypatch.setattr(settings, "highlight_max_clips", 2)
    monkeypatch.setattr(settings, "auto_build_videos", True)
    monkeypatch.setattr(settings, "max_short_video_seconds", 4)
    result = process_new_assets(db)
    assert len(result["generated_packs"]) == 1
    pack = db.scalar(select(ContentPack))
    assert pack is not None
    highlight = db.scalar(
        select(MediaArtifact).where(
            MediaArtifact.pack_id == pack.id, MediaArtifact.kind == "highlight_master"
        )
    )
    assert highlight is not None
    assert resolve_media_path(highlight.path).exists()
    assert all(post.video_path for post in pack.posts)
