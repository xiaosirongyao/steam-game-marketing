from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Asset, SystemState
from app.services.media import probe_media
from app.utils import sha256_file, utcnow

log = logging.getLogger(__name__)

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
TEXT_EXT = {".md", ".txt", ".log"}


def classify(path: Path) -> str | None:
    suffix = path.suffix.lower()
    if suffix in VIDEO_EXT:
        return "video"
    if suffix in IMAGE_EXT:
        return "image"
    if suffix in TEXT_EXT:
        return "text"
    return None


def load_game_brief(max_chars: int = 20000) -> str:
    parts: list[str] = []
    brief = settings.brief_path
    if brief.exists():
        try:
            parts.append(brief.read_text(encoding="utf-8", errors="replace")[:max_chars])
        except OSError:
            log.warning("无法读取游戏资料文件: %s", brief)
    parts.append(
        "\n## 结构化信息\n"
        f"- 游戏名: {settings.game_name}\n"
        f"- 一句话卖点: {settings.game_tagline}\n"
        f"- 类型: {settings.game_genre}\n"
        f"- 商店页: {settings.game_store_url}\n"
        f"- 目标玩家: {settings.game_target_audience}\n"
        f"- 语气: {settings.game_tone}\n"
        f"- 简介: {settings.game_description}\n"
    )
    return "\n".join(parts)[:max_chars]


def _get_state(db: Session, key: str) -> SystemState | None:
    return db.get(SystemState, key)


def scan_assets(db: Session, trigger: str = "manual") -> dict:
    """Scan the assets directory and register only content-unique files."""
    settings.ensure_dirs()
    root = settings.assets_path
    added: list[Asset] = []
    skipped = 0
    ignored = 0
    failed = 0
    seen: set[str] = set()

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if any(part.startswith(".") for part in relative.parts):
            ignored += 1
            continue
        kind = classify(path)
        if not kind:
            ignored += 1
            continue
        try:
            digest = sha256_file(path)
        except OSError as exc:
            log.warning("读取素材失败 %s: %s", relative, exc)
            failed += 1
            continue
        seen.add(digest)
        exists = db.scalar(select(Asset).where(Asset.sha256 == digest))
        if exists:
            skipped += 1
            continue

        marker = path.with_name(path.name + ".simulated")
        is_simulated = marker.exists() or "simulated" in path.name.lower()
        meta: dict = {
            "asset_uid": digest[:12],
            "sha256": digest,
            "simulated": is_simulated,
            "source_ext": path.suffix.lower(),
        }
        sidecar = path.with_name(path.name + ".asset.json")
        if sidecar.exists():
            try:
                import json

                extra = json.loads(sidecar.read_text(encoding="utf-8"))
                if isinstance(extra, dict):
                    meta.update({k: v for k, v in extra.items() if k not in {"sha256", "asset_uid"}})
                    if extra.get("simulated"):
                        is_simulated = True
            except (OSError, ValueError):
                log.warning("素材 sidecar 解析失败: %s", sidecar.name)
        meta["simulated"] = is_simulated

        duration = width = height = None
        if kind in {"video", "image"}:
            probe = probe_media(path)
            duration, width, height = probe["duration"], probe["width"], probe["height"]
            meta.update(
                {
                    "has_audio": probe["has_audio"],
                    "duration": duration,
                    "width": width,
                    "height": height,
                }
            )
        elif kind == "text":
            try:
                meta["preview"] = path.read_text(encoding="utf-8", errors="replace")[:2000]
            except OSError:
                pass

        asset = Asset(
            filename=path.name,
            rel_path=str(relative).replace("\\", "/"),
            sha256=digest,
            kind=kind,
            size_bytes=path.stat().st_size,
            mtime=path.stat().st_mtime,
            duration=duration,
            width=width,
            height=height,
            status="new",
            meta_json=meta,
        )
        db.add(asset)
        db.flush()
        added.append(asset)

    state = _get_state(db, "last_scan_at")
    if state:
        state.value = utcnow().isoformat()
    db.commit()

    result = {
        "trigger": trigger,
        "scanned": len(seen) + ignored + failed,
        "new_assets": len(added),
        "skipped_duplicates": skipped,
        "ignored": ignored,
        "failed": failed,
        "asset_ids": [a.id for a in added],
    }
    log.info(
        "素材扫描完成: 新增=%s 重复=%s 忽略=%s", result["new_assets"], skipped, ignored
    )
    return result
