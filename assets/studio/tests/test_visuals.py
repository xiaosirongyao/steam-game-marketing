from __future__ import annotations

from pathlib import Path

import pytest

from app.config import settings
from app.models import Asset
from app.services.media import ffprobe_summary
from app.services.video import VideoError, generate_demo_video, resolve_media_path
from app.services.visuals import (
    build_covers,
    extract_keyframes,
    make_preview,
    make_thumbnail,
    prepare_asset_visuals,
)


@pytest.fixture()
def asset(db, monkeypatch):
    monkeypatch.setattr(settings, "vision_max_frames", 2)
    monkeypatch.setattr(settings, "vision_image_max_width", 640)
    video = settings.assets_path / "frames_test.mp4"
    try:
        generate_demo_video(video, seconds=2)
    except VideoError as exc:
        pytest.skip(f"FFmpeg 不可用: {exc}")
    row = Asset(
        filename=video.name,
        rel_path=video.name,
        sha256="c" * 64,
        kind="video",
        duration=2.0,
        width=1280,
        height=720,
        meta_json={},
    )
    db.add(row)
    db.commit()
    return row


def test_keyframes_preview_thumbnail_and_covers(asset, db):
    result = prepare_asset_visuals(asset)
    frames = result["frames"]
    assert len(frames) == 2
    for frame in frames:
        assert resolve_media_path(frame["path"]).exists()
        info = ffprobe_summary(resolve_media_path(frame["path"]))
        assert info["width"] == 640
    assert result["preview"] and resolve_media_path(result["preview"]).exists()
    assert result["thumbnail"] and resolve_media_path(result["thumbnail"]).exists()
    assert ffprobe_summary(resolve_media_path(result["thumbnail"]))["width"] == 1280

    covers = build_covers(asset, frames, "Test Game: visible shapes", pack_id=99)
    assert set(covers) == {"vertical", "horizontal"}
    assert ffprobe_summary(resolve_media_path(covers["vertical"]))["height"] == 1920
    assert ffprobe_summary(resolve_media_path(covers["horizontal"]))["width"] == 1280


def test_extract_keyframes_for_image(db, monkeypatch):
    monkeypatch.setattr(settings, "vision_image_max_width", 640)
    from app.services.media import ffmpeg_bin, run

    img = settings.assets_path / "still.png"
    proc = run(
        [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc2=size=1280x720", "-frames:v", "1", str(img)],
        timeout=60,
    )
    if proc.returncode != 0:
        pytest.skip("无法生成测试图片")
    asset = Asset(
        filename=img.name, rel_path=img.name, sha256="d" * 64,
        kind="image", width=1280, height=720, meta_json={},
    )
    db.add(asset)
    db.commit()
    frames = extract_keyframes(asset, 2)
    assert len(frames) == 1
    assert Path(resolve_media_path(frames[0]["path"])).exists()
