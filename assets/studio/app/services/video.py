from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import PROJECT_ROOT, settings
from app.constants import VIDEO_PRESETS
from app.models import Asset, ContentPack, Post
from app.services.media import MediaError, ffmpeg_bin, ffprobe_summary, run

log = logging.getLogger(__name__)


class VideoError(RuntimeError):
    pass


def _rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT)).replace("\\", "/")
    except ValueError:
        return str(path.resolve()).replace("\\", "/")


def resolve_media_path(value: str | None) -> Path | None:
    if not value:
        return None
    p = Path(value)
    return p if p.is_absolute() else (PROJECT_ROOT / p)


def _srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(path: Path, lines: list[str], total_seconds: float = 8.0) -> Path:
    cues = [line.strip() for line in lines if line and line.strip()][:6] or ["Wishlist on Steam"]
    slice_len = max(1.2, total_seconds / max(1, len(cues)))
    out: list[str] = []
    for idx, line in enumerate(cues, start=1):
        start = (idx - 1) * slice_len
        end = min(total_seconds, start + slice_len - 0.15)
        out.extend([str(idx), f"{_srt_time(start)} --> {_srt_time(end)}", line, ""])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    return path


def _font_available() -> bool:
    if settings.font_file:
        return Path(settings.font_file).exists()
    candidates = [
        Path("C:/Windows/Fonts/arialbd.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    return any(p.exists() for p in candidates)


def _subtitle_filter(srt: Path) -> str:
    path = str(srt.resolve()).replace("\\", "/").replace(":", "\\:")
    style = "FontSize=16,Outline=2,Shadow=1,MarginV=64,Alignment=2"
    return f"subtitles='{path}':force_style='{style}'"


def _build_cmd(
    input_args: list[str],
    dest: Path,
    width: int,
    height: int,
    max_seconds: int,
    srt: Path | None,
    has_audio: bool,
    preserve_frame: bool = False,
) -> list[str]:
    if preserve_frame:
        vf = (f"scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
              f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0x0b1017,setsar=1,fps=30")
    else:
        vf = (f"scale={width}:{height}:force_original_aspect_ratio=increase,"
              f"crop={width}:{height},setsar=1,fps=30")
    if srt and settings.burn_subtitles and _font_available():
        vf += "," + _subtitle_filter(srt)
    cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", *input_args]
    if not has_audio:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
    cmd += [
        "-t", str(max_seconds),
        "-vf", vf,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "21",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        "-c:a", "aac",
        "-b:a", "128k",
        "-shortest",
        str(dest),
    ]
    return cmd


def build_platform_video(
    asset: Asset,
    platform: str,
    dest: Path,
    caption_lines: list[str],
    source_override: Path | None = None,
) -> Path:
    preset = VIDEO_PRESETS.get(platform, VIDEO_PRESETS["x"])
    width, height = preset["width"], preset["height"]
    max_seconds = min(preset["max_seconds"], settings.max_short_video_seconds)
    if source_override is not None:
        source = source_override
    else:
        source = settings.assets_path / asset.rel_path
        if not source.exists():
            source = resolve_media_path(asset.rel_path)
    if source is None or not source.exists():
        raise VideoError(f"找不到素材文件: {asset.rel_path}")

    dest.parent.mkdir(parents=True, exist_ok=True)
    srt = write_srt(dest.with_suffix(".srt"), caption_lines, total_seconds=min(8, max_seconds))
    probe = ffprobe_summary(source)
    has_audio = bool(probe.get("has_audio"))
    source_width, source_height = probe.get("width"), probe.get("height")
    preserve_frame = bool(source_width and source_height and abs(source_width / source_height / (width / height) - 1) > 0.12)

    if asset.kind == "video":
        input_args = ["-i", str(source)]
    elif asset.kind == "image":
        input_args = ["-loop", "1", "-i", str(source), "-t", str(max_seconds)]
        has_audio = False
    else:
        color = "0x101820"
        input_args = ["-f", "lavfi", "-i", f"color=c={color}:s={width}x{height}:d={max_seconds}:r=30"]
        has_audio = False

    cmd = _build_cmd(input_args, dest, width, height, max_seconds, srt, has_audio, preserve_frame)
    proc = run(cmd, timeout=300)
    if proc.returncode != 0 and settings.burn_subtitles and srt:
        log.warning("字幕烧录失败，重试不带字幕: %s", (proc.stderr or "")[-300:])
        cmd = _build_cmd(input_args, dest, width, height, max_seconds, None, has_audio, preserve_frame)
        proc = run(cmd, timeout=300)
    if proc.returncode != 0:
        raise VideoError(f"FFmpeg 失败: {(proc.stderr or '')[-500:]}")
    return dest


def build_pack_videos(
    db: Session, asset: Asset, pack: ContentPack, source_override: Path | None = None
) -> dict[str, str]:
    """Build one vertical and one landscape cut, then reuse for platforms."""
    base = settings.videos_path / f"pack_{pack.id}"
    base.mkdir(parents=True, exist_ok=True)
    lines = [pack.hook, *[h for h in (pack.highlights or [])[:2]], f"{settings.game_name} — Discover on Steam"]
    result: dict[str, str] = {}
    cache: dict[tuple[int, int], str] = {}
    try:
        for post in pack.posts:
            preset = VIDEO_PRESETS.get(post.platform, VIDEO_PRESETS["x"])
            key = (preset["width"], preset["height"])
            if key not in cache:
                suffix = "vertical" if preset["height"] > preset["width"] else "landscape"
                dest = base / f"{suffix}.mp4"
                build_platform_video(
                    asset, post.platform, dest, lines, source_override=source_override
                )
                cache[key] = _rel(dest)
            post.video_path = cache[key]
            result[post.platform] = cache[key]
        thumb = base / "thumb.jpg"
        source = resolve_media_path(next(iter(cache.values())))
        if source:
            proc = run(
                [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
                 "-ss", "1", "-i", str(source), "-frames:v", "1", "-q:v", "3", str(thumb)],
                timeout=60,
            )
            if proc.returncode == 0:
                result["_thumbnail"] = _rel(thumb)
        db.flush()
    except (MediaError, VideoError, OSError) as exc:
        log.warning("视频生成失败 pack=%s: %s", pack.id, exc)
        raise VideoError(str(exc)) from exc
    return result


def generate_demo_video(dest: Path, seconds: int = 8) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate=30:duration={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=330:sample_rate=48000:duration={seconds}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k", "-shortest", "-movflags", "+faststart", str(dest),
    ]
    proc = run(cmd, timeout=180)
    if proc.returncode != 0:
        raise VideoError(f"生成演示视频失败: {(proc.stderr or '')[-500:]}")
    return dest


def cleanup_orphans() -> int:
    """Remove empty video folders; never deletes generated media automatically."""
    removed = 0
    if not settings.videos_path.exists():
        return removed
    for folder in settings.videos_path.iterdir():
        if folder.is_dir() and not any(folder.iterdir()):
            shutil.rmtree(folder, ignore_errors=True)
            removed += 1
    return removed
