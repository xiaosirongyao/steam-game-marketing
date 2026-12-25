from __future__ import annotations

import logging
import shutil
from pathlib import Path

from app.config import PROJECT_ROOT, settings
from app.models import Asset
from app.services.media import MediaError, ffmpeg_bin, probe_media, run
from app.services.video import VideoError, resolve_media_path, write_srt

log = logging.getLogger(__name__)


class VisualArtifactError(RuntimeError):
    pass


def artifact_dir(asset_id: int) -> Path:
    path = settings.asset_artifacts_path / f"asset_{asset_id}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT)).replace("\\", "/")
    except ValueError:
        return str(path.resolve()).replace("\\", "/")


def _source(asset: Asset) -> Path:
    path = settings.assets_path / asset.rel_path
    if not path.exists():
        alt = resolve_media_path(asset.rel_path)
        if alt and alt.exists():
            return alt
    if not path.exists():
        raise VisualArtifactError(f"找不到素材文件: {asset.rel_path}")
    return path


def _keyframe_times(duration: float | None, count: int) -> list[float]:
    if not duration or duration <= 0:
        return [0.0]
    if duration < 1.0:
        return [0.0]
    if count <= 1:
        return [min(duration * 0.1, 1.0)]
    fractions = [0.06, 0.32, 0.58, 0.82, 0.94][:count]
    times = []
    for frac in fractions:
        t = round(min(max(duration * frac, 0.0), max(duration - 0.08, 0.0)), 3)
        if not times or t - times[-1] >= 0.25:
            times.append(t)
    return times or [0.0]


def extract_keyframes(
    asset: Asset, count: int | None = None, *, source_override: Path | None = None,
    duration_limit: float | None = None,
) -> list[dict]:
    """Extract real frames with FFmpeg. No frame means no visual claims are possible."""
    if asset.kind not in {"video", "image"}:
        return []
    count = max(1, min(count or settings.vision_max_frames, 4))
    source = source_override or _source(asset)
    dest_dir = artifact_dir(asset.id)
    for old in dest_dir.glob("keyframe_*.jpg"):
        old.unlink(missing_ok=True)

    duration = probe_media(source).get("duration") if source_override else asset.duration
    if duration is None and asset.kind == "video":
        duration = probe_media(source).get("duration")
    if duration and duration_limit:
        duration = min(duration, duration_limit)
    times = [0.0] if asset.kind == "image" else _keyframe_times(duration, count)

    frames: list[dict] = []
    for idx, timestamp in enumerate(times, start=1):
        dest = dest_dir / f"keyframe_{idx:02d}.jpg"
        width = max(320, settings.vision_image_max_width)
        cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error"]
        if asset.kind == "video":
            cmd += ["-ss", f"{timestamp:.3f}"]
        cmd += ["-i", str(source)]
        cmd += [
            "-vf", f"scale={width}:-2:force_original_aspect_ratio=decrease",
            "-q:v", "3", "-frames:v", "1", str(dest),
        ]
        proc = run(cmd, timeout=120)
        if proc.returncode != 0 or not dest.exists():
            raise VisualArtifactError(
                f"关键帧提取失败 (frame {idx} @ {timestamp}s): {(proc.stderr or '')[-300:]}"
            )
        info = probe_media(dest)
        frames.append(
            {
                "index": idx,
                "timestamp": round(timestamp, 3),
                "path": _rel(dest),
                "width": info.get("width"),
                "height": info.get("height"),
            }
        )
    if not frames:
        raise VisualArtifactError("未提取到任何关键帧")
    return frames


def make_preview(frames: list[dict], asset_id: int) -> str | None:
    if not frames:
        return None
    dest_dir = artifact_dir(asset_id)
    dest = dest_dir / "preview_contact_sheet.jpg"
    seq = dest_dir / "keyframe_%02d.jpg"
    cmd = [
        ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
        "-framerate", "1", "-start_number", "1", "-i", str(seq),
        "-vf",
        "scale=640:360:force_original_aspect_ratio=decrease,"
        "pad=640:360:(ow-iw)/2:(oh-ih)/2:color=0x0b1017,tile=2x2",
        "-frames:v", "1", "-q:v", "3", str(dest),
    ]
    proc = run(cmd, timeout=120)
    if proc.returncode == 0 and dest.exists():
        return _rel(dest)
    log.warning("预览拼图生成失败，回退为第一帧: %s", (proc.stderr or "")[-200:])
    first = resolve_media_path(frames[0]["path"])
    if first and first.exists():
        fallback = dest_dir / "preview.jpg"
        shutil.copy2(first, fallback)
        return _rel(fallback)
    return None


def make_thumbnail(frames: list[dict], asset_id: int) -> str | None:
    if not frames:
        return None
    source = resolve_media_path(frames[0]["path"])
    if not source or not source.exists():
        return None
    dest = artifact_dir(asset_id) / "thumbnail.jpg"
    proc = run(
        [
            ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(source),
            "-vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720",
            "-frames:v", "1", "-q:v", "2", str(dest),
        ],
        timeout=120,
    )
    return _rel(dest) if proc.returncode == 0 and dest.exists() else None


def _font_file() -> Path | None:
    candidates = []
    if settings.font_file:
        candidates.append(Path(settings.font_file))
    candidates += [
        Path("C:/Windows/Fonts/arialbd.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    return next((p for p in candidates if p.exists()), None)


def _draw_escape(value: str) -> str:
    return (
        value.replace("\\", "")
        .replace(":", "\\:")
        .replace("'", "")
        .replace("%", "\\%")
        .replace("\n", " ")
    )


def _font_filter_path(path: Path) -> str:
    return str(path).replace("\\", "/").replace(":", "\\:")


def make_cover(
    source_frame: str,
    asset_id: int,
    orientation: str,
    title: str,
    cta: str = "Wishlist on Steam",
    pack_id: int | None = None,
) -> str | None:
    source = resolve_media_path(source_frame)
    if not source or not source.exists():
        return None
    width, height = (1080, 1920) if orientation == "vertical" else (1280, 720)
    dest_dir = artifact_dir(asset_id) / (f"pack_{pack_id}" if pack_id else "covers")
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"cover_{orientation}.jpg"
    font = _font_file()
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},drawbox=x=0:y=ih*0.60:w=iw:h=ih*0.40:"
        f"color=black@0.58:t=fill"
    )
    if font:
        font_arg = _font_filter_path(font)
        title_size = 62 if orientation == "vertical" else 46
        cta_size = 38 if orientation == "vertical" else 30
        vf += (
            f",drawtext=fontfile='{font_arg}':text='{_draw_escape(title[:70])}':"
            f"fontcolor=white:fontsize={title_size}:line_spacing=8:"
            f"x=(w-text_w)/2:y=h*0.64:box=1:boxcolor=black@0.15:boxborderw=18"
            f",drawtext=fontfile='{font_arg}':text='{_draw_escape(cta)}':"
            f"fontcolor=0x6ee7b7:fontsize={cta_size}:"
            f"x=(w-text_w)/2:y=h*0.82"
        )
    proc = run(
        [
            ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(source),
            "-vf", vf, "-frames:v", "1", "-q:v", "2", str(dest),
        ],
        timeout=120,
    )
    if proc.returncode != 0 or not dest.exists():
        log.warning("封面文字渲染失败，回退为无文字封面: %s", (proc.stderr or "")[-300:])
        fallback_vf = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
        )
        proc = run(
            [
                ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(source),
                "-vf", fallback_vf, "-frames:v", "1", "-q:v", "2", str(dest),
            ],
            timeout=120,
        )
    return _rel(dest) if proc.returncode == 0 and dest.exists() else None


def prepare_asset_visuals(
    asset: Asset, count: int | None = None, *, source_override: Path | None = None,
    duration_limit: float | None = None,
) -> dict:
    frames = extract_keyframes(asset, count, source_override=source_override, duration_limit=duration_limit)
    preview = make_preview(frames, asset.id) if frames else None
    thumbnail = make_thumbnail(frames, asset.id) if frames else None
    return {
        "frames": frames,
        "preview": preview,
        "thumbnail": thumbnail,
    }


def build_covers(
    asset: Asset, frames: list[dict], title: str, pack_id: int | None = None
) -> dict[str, str]:
    if not frames:
        return {}
    covers: dict[str, str] = {}
    for orientation in ("vertical", "horizontal"):
        path = make_cover(frames[0]["path"], asset.id, orientation, title, pack_id=pack_id)
        if path:
            covers[orientation] = path
    return covers


def make_captions(asset_id: int, lines: list[str], total_seconds: float = 8.0) -> str:
    dest = artifact_dir(asset_id) / "captions.srt"
    write_srt(dest, lines, total_seconds=total_seconds)
    return _rel(dest)
