from __future__ import annotations

import logging
import re
from pathlib import Path

from app.config import PROJECT_ROOT, settings
from app.models import Asset
from app.services.media import ffmpeg_bin, ffprobe_summary, run
from app.services.video import resolve_media_path

log = logging.getLogger(__name__)


class HighlightError(RuntimeError):
    pass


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
        raise HighlightError(f"找不到素材: {asset.rel_path}")
    return path


def detect_scene_times(source: Path, threshold: float | None = None) -> list[float]:
    threshold = settings.highlight_scene_threshold if threshold is None else threshold
    proc = run(
        [
            ffmpeg_bin(), "-hide_banner", "-i", str(source),
            "-vf", f"select='gt(scene,{threshold})',showinfo",
            "-an", "-f", "null", "-",
        ],
        timeout=180,
    )
    times = []
    for match in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", proc.stderr or ""):
        value = round(float(match.group(1)), 2)
        if not times or value - times[-1] > 0.4:
            times.append(value)
    return times


def _audio_score(source: Path, start: float, duration: float) -> float:
    proc = run(
        [
            ffmpeg_bin(), "-hide_banner", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}",
            "-i", str(source), "-vn", "-af", "volumedetect", "-f", "null", "-",
        ],
        timeout=90,
    )
    text = proc.stderr or ""
    mean = re.search(r"mean_volume:\s*(-?[0-9.]+)\s*dB", text)
    peak = re.search(r"max_volume:\s*(-?[0-9.]+)\s*dB", text)
    mean_v = float(mean.group(1)) if mean else -60.0
    peak_v = float(peak.group(1)) if peak else -60.0
    return round((mean_v + 60.0) + (peak_v + 60.0) * 0.5, 2)


def _candidate_windows(duration: float, scene_times: list[float], clip_seconds: int, limit: int) -> list[dict]:
    clip = max(2.0, min(float(clip_seconds), 15.0))
    starts: list[tuple[float, bool]] = []
    if scene_times:
        n = min(limit * 2, len(scene_times))
        for t in [scene_times[round(i*(len(scene_times)-1)/max(n-1,1))] for i in range(n)]:
            starts.append((max(0.0, t - 0.2), True))
    if len(starts) < limit:
        count = max(limit, 4)
        for idx in range(count):
            t = duration * (idx + 1) / (count + 1) - clip / 2
            starts.append((max(0.0, min(t, max(0.0, duration - clip))), False))
    windows = []
    seen = set()
    for start, boundary in starts:
        start = round(min(start, max(0.0, duration - clip)), 2)
        key = round(start, 1)
        if key in seen:
            continue
        seen.add(key)
        windows.append({"start": start, "end": round(start + clip, 2), "scene_boundary": boundary})
        if len(windows) >= max(limit * 2, limit):
            break
    return windows


def build_highlight_master(
    asset: Asset,
    clip_seconds: int | None = None,
    max_clips: int | None = None,
) -> dict | None:
    """Select scene/audio-energetic windows, cut and concatenate a highlight master.

    This is an automatic scene/audio heuristic, not semantic AI highlight detection.
    It never claims to have watched audio content semantically.
    """
    if asset.kind != "video":
        return None
    source = _source(asset)
    info = ffprobe_summary(source)
    duration = info.get("duration") or asset.duration
    if not duration or duration < 5:
        return None
    clip_seconds = clip_seconds or settings.highlight_clip_seconds
    max_clips = max_clips or settings.highlight_max_clips
    scene_times = detect_scene_times(source)
    windows = _candidate_windows(float(duration), scene_times, clip_seconds, max(2, max_clips, settings.highlight_candidates))
    for item in windows:
        item["audio_score"] = _audio_score(source, item["start"], item["end"] - item["start"]) if info.get("has_audio") else 0
        proc = run([ffmpeg_bin(), "-hide_banner", "-ss", str(item["start"]), "-t",
                    str(item["end"]-item["start"]), "-i", str(source), "-an", "-vf",
                    "fps=3,scale=160:90,tblend=all_mode=difference,signalstats,metadata=print:key=lavfi.signalstats.YAVG",
                    "-f","null","-"],timeout=60)
        motion = sorted(float(v) for v in re.findall(r"YAVG=([0-9.]+)", proc.stderr or ""))
        item["motion"] = round(motion[int(len(motion)*0.7)] if motion else 0,2)
        item["score"] = round(item["motion"] + item["audio_score"] + (5.0 if item["scene_boundary"] else 0.0), 2)

    ranked = sorted(windows, key=lambda x: x["score"], reverse=True)
    selected = []
    for item in ranked:
        if any(item["start"] < other["end"] - 0.1 and item["end"] > other["start"] + 0.1 for other in selected):
            continue
        selected.append(item)
        if len(selected) >= max(1, max_clips):
            break
    if not selected:
        return None
    selected.sort(key=lambda x: x["start"])

    out_dir = settings.outputs_path / "highlights" / f"asset_{asset.id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    parts = []
    has_audio = bool(info.get("has_audio"))
    for idx, item in enumerate(selected, start=1):
        part = out_dir / f"part_{idx}.mp4"
        cmd = [
            ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{item['start']:.3f}", "-t", f"{item['end'] - item['start']:.3f}",
            "-i", str(source),
        ]
        if not has_audio:
            cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        cmd += [
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-shortest", str(part),
        ]
        proc = run(cmd, timeout=300)
        if proc.returncode != 0 or not part.exists():
            raise HighlightError(f"高光切片失败: {(proc.stderr or '')[-300:]}")
        parts.append(part)

    concat_list = out_dir / "parts.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.name}'" for p in parts),
        encoding="utf-8",
    )
    final = out_dir / "highlight.mp4"
    cmd = [
        ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_list),
        "-c", "copy", "-movflags", "+faststart", str(final),
    ]
    proc = run(cmd, timeout=300)
    if proc.returncode != 0 or not final.exists():
        cmd = [
            ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(final),
        ]
        proc = run(cmd, timeout=300)
    if proc.returncode != 0 or not final.exists():
        raise HighlightError(f"高光拼接失败: {(proc.stderr or '')[-300:]}")
    for part in parts:
        part.unlink(missing_ok=True)
    concat_list.unlink(missing_ok=True)
    out_info = ffprobe_summary(final)
    segments = [
        {
            "start": item["start"], "end": item["end"],
            "score": item["score"], "audio_score": item["audio_score"],
            "motion": item["motion"],
            "scene_boundary": item["scene_boundary"],
        }
        for item in selected
    ]
    return {
        "path": _rel(final),
        "segments": segments,
        "duration": out_info.get("duration") or (selected[-1]["end"] - selected[0]["start"]),
        "selection": "scene_boundary + audio_energy + motion heuristic",
        "candidate_count": len(windows),
        "scene_count": len(scene_times),
    }
