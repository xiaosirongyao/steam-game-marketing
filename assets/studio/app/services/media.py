from __future__ import annotations

import json
import logging
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

from app.config import PROJECT_ROOT, settings

log = logging.getLogger(__name__)


class MediaError(RuntimeError):
    pass


def _win_winget_glob(name: str) -> str | None:
    roots = [
        Path.home() / "AppData/Local/Microsoft/WinGet/Packages",
    ]
    for root in roots:
        if root.exists():
            for candidate in root.glob(f"**/bin/{name}.exe"):
                return str(candidate)
    return None


@lru_cache(maxsize=8)
def resolve_binary(name: str) -> str:
    direct = shutil.which(name)
    if direct:
        return direct
    if name in {"ffmpeg", "ffprobe"}:
        found = _win_winget_glob(name)
        if found:
            return found
        for base in (Path("C:/ffmpeg/bin"), PROJECT_ROOT / "bin"):
            candidate = base / f"{name}.exe"
            if candidate.exists():
                return str(candidate)
    raise MediaError(
        f"未找到 {name}。请安装 FFmpeg（Windows: winget install Gyan.FFmpeg）并重新打开终端，"
        f"或在 .env 中设置绝对路径。"
    )


def ffmpeg_bin() -> str:
    return resolve_binary(settings.ffmpeg_bin)


def ffprobe_bin() -> str:
    return resolve_binary(settings.ffprobe_bin)


def ffmpeg_available() -> bool:
    try:
        return bool(ffmpeg_bin()) and bool(ffprobe_bin())
    except MediaError:
        return False


def run(cmd: list[str], timeout: int = 180) -> subprocess.CompletedProcess[str]:
    log.debug("执行命令: %s", cmd[0])
    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise MediaError(f"命令不存在: {cmd[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaError(f"媒体处理超时（>{timeout}s）") from exc


def probe_media(path: Path) -> dict:
    """Return duration/width/height/audio info. Never raises for unreadable files."""
    info: dict = {"duration": None, "width": None, "height": None, "has_audio": False}
    try:
        proc = run(
            [
                ffprobe_bin(),
                "-v", "error",
                "-print_format", "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            timeout=45,
        )
        if proc.returncode != 0:
            return info
        data = json.loads(proc.stdout or "{}")
        fmt = data.get("format", {}) or {}
        if fmt.get("duration"):
            info["duration"] = round(float(fmt["duration"]), 3)
        for stream in data.get("streams", []) or []:
            if stream.get("codec_type") == "video" and info["width"] is None:
                info["width"] = int(stream.get("width") or 0) or None
                info["height"] = int(stream.get("height") or 0) or None
                if stream.get("duration"):
                    info["duration"] = info["duration"] or round(float(stream["duration"]), 3)
            if stream.get("codec_type") == "audio":
                info["has_audio"] = True
    except Exception as exc:  # noqa: BLE001 - probing must degrade gracefully
        log.debug("ffprobe 失败 %s: %s", path.name, type(exc).__name__)
    return info


def ffprobe_summary(path: Path) -> dict:
    return probe_media(path)
