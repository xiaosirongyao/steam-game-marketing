from __future__ import annotations

from pathlib import Path

import pytest

from app.config import settings
from app.models import Asset
from app.services.media import ffprobe_summary
from app.services.video import VideoError, build_platform_video, generate_demo_video, resolve_media_path, write_srt


@pytest.fixture()
def demo_video():
    dest = settings.assets_path / "demo.mp4"
    try:
        generate_demo_video(dest, seconds=2)
    except VideoError as exc:
        pytest.skip(f"FFmpeg 不可用: {exc}")
    return dest


def test_generate_vertical_video(demo_video):
    asset = Asset(
        filename=demo_video.name,
        rel_path=demo_video.name,
        sha256="x" * 64,
        kind="video",
        meta_json={},
    )
    dest = settings.videos_path / "test" / "vertical.mp4"
    build_platform_video(asset, "tiktok", dest, ["Wishlist now", "Perfect parry"])
    assert dest.exists() and dest.stat().st_size > 1000
    info = ffprobe_summary(dest)
    assert info["width"] == 1080
    assert info["height"] == 1920
    assert resolve_media_path(str(dest)).exists()
    assert dest.with_suffix(".srt").exists()


def test_generate_landscape_video(demo_video):
    asset = Asset(
        filename=demo_video.name,
        rel_path=demo_video.name,
        sha256="y" * 64,
        kind="video",
        meta_json={},
    )
    dest = settings.videos_path / "test" / "landscape.mp4"
    build_platform_video(asset, "x", dest, ["Hook line"])
    info = ffprobe_summary(dest)
    assert (info["width"], info["height"]) == (1280, 720)


def test_srt_format(tmp_path: Path):
    srt = write_srt(tmp_path / "a.srt", ["one", "two"], total_seconds=2)
    text = srt.read_text(encoding="utf-8")
    assert "00:00:00,000 -->" in text
    assert "one" in text and "two" in text
