from __future__ import annotations

import csv
import io
import logging
import re
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import SocialMetric
from app.services.games import ensure_default_game
from app.services.steam_import import _normalize_header, _parse_date, _parse_float, _parse_int
from app.utils import utcnow

log = logging.getLogger(__name__)

ALIASES = {
    "game_id": {"game_id", "game", "游戏"},
    "date": {"date", "day", "日期"},
    "platform": {"platform", "source", "utm_source", "平台", "渠道"},
    "campaign": {"campaign", "utm_campaign", "活动"},
    "content_id": {"content_id", "content", "utm_content", "内容"},
    "impressions": {"impressions", "impression", "views", "曝光", "曝光量"},
    "clicks": {"clicks", "click", "link_clicks", "点击", "点击量"},
    "spend": {"spend", "cost", "ad_spend", "花费", "成本"},
    "post_id": {"post_id", "post", "帖子"},
    "source": {"source_name", "data_source"},
}


def _map_headers(headers: list[str]) -> dict[str, str]:
    normalized = {_normalize_header(h): h for h in headers}
    mapping = {}
    for field, aliases in ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[field] = normalized[alias]
                break
    missing = {"date", "platform"} - set(mapping)
    if missing:
        raise ValueError(f"社交媒体 CSV 缺少必需列: {', '.join(sorted(missing))}")
    return mapping


def import_social_bytes(
    db: Session, raw: bytes, filename: str = "social.csv", actor: str = "system",
    game_id: str | None = None,
) -> dict:
    from app.services.state import audit

    default_game = ensure_default_game(db)
    resolved_game = (game_id or default_game.game_id)[:80]
    settings.social_csv_path.mkdir(parents=True, exist_ok=True)
    stamp = utcnow().strftime("%Y%m%d_%H%M%S_%f")
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", filename)[:80] or "social.csv"
    archive = settings.social_csv_path / f"{stamp}_{safe}"
    archive.write_bytes(raw)

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("gb18030", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV 为空或缺少表头")
    mapping = _map_headers(list(reader.fieldnames))

    imported = updated = skipped = 0
    errors: list[str] = []
    for line_no, row in enumerate(reader, start=2):
        try:
            day = _parse_date(row.get(mapping["date"], ""))
            platform = (row.get(mapping["platform"], "") or "").strip()[:40]
            if not platform:
                raise ValueError("platform 为空")
            row_game = (row.get(mapping.get("game_id", ""), "") or "").strip()[:80] or resolved_game
            campaign = (row.get(mapping.get("campaign", ""), "") or "").strip()[:160]
            content = (row.get(mapping.get("content_id", ""), "") or "").strip()[:160]
            impressions = _parse_int(row.get(mapping.get("impressions", ""), ""))
            clicks = _parse_int(row.get(mapping.get("clicks", ""), ""))
            spend = _parse_float(row.get(mapping.get("spend", ""), ""))
            post_id_text = (row.get(mapping.get("post_id", ""), "") or "").strip()
            post_id = int(post_id_text) if post_id_text.isdigit() else None
            if any(v < 0 for v in (impressions, clicks, spend)):
                raise ValueError("曝光/点击/花费不能为负数")
        except (ValueError, TypeError) as exc:
            errors.append(f"第 {line_no} 行: {exc}")
            skipped += 1
            continue

        existing = db.scalar(
            select(SocialMetric).where(
                SocialMetric.game_id == row_game,
                SocialMetric.date == day,
                SocialMetric.platform == platform,
                SocialMetric.campaign == campaign,
                SocialMetric.content_id == content,
            )
        )
        if existing:
            existing.impressions = impressions
            existing.clicks = clicks
            existing.spend = spend
            existing.post_id = post_id
            existing.imported_at = utcnow()
            updated += 1
        else:
            db.add(
                SocialMetric(
                    game_id=row_game, date=day, platform=platform,
                    campaign=campaign, content_id=content, post_id=post_id,
                    impressions=impressions, clicks=clicks, spend=spend,
                    source="csv",
                )
            )
            imported += 1
    db.commit()
    result = {
        "ok": True, "filename": archive.name, "game_id": resolved_game,
        "imported": imported, "updated": updated, "skipped": skipped,
        "errors": errors[:20], "rows": imported + updated,
    }
    audit(db, actor, "social_csv_imported", "social_metrics", archive.name[:80],
          {k: result[k] for k in ("imported", "updated", "skipped")})
    db.commit()
    log.info("社交 CSV 导入: 新增=%s 更新=%s 跳过=%s", imported, updated, skipped)
    return result


def import_social_path(db: Session, path: Path, actor: str = "system") -> dict:
    if not path.exists():
        raise FileNotFoundError(f"CSV 不存在: {path}")
    return import_social_bytes(db, path.read_bytes(), path.name, actor)


def demo_social_csv() -> str:
    return (
        "date,platform,campaign,content_id,impressions,clicks,spend\n"
        "2026-10-27,x,neon-drift-rogue-circuit,pack5_x,12000,420,0\n"
        "2026-10-27,youtube_shorts,neon-drift-rogue-circuit,pack5_youtube_shorts,38000,1100,0\n"
        "2026-10-28,tiktok,neon-drift-rogue-circuit,pack5_tiktok,65000,2100,25\n"
        "2026-10-28,discord,neon-drift-rogue-circuit,pack5_discord,8000,260,0\n"
        "2026-10-29,reddit,neon-drift-rogue-circuit,pack5_reddit,15000,390,0\n"
        "2026-10-30,x,neon-drift-rogue-circuit,pack5_x,14000,510,0\n"
        "2026-10-30,youtube_shorts,neon-drift-rogue-circuit,pack5_youtube_shorts,42000,1250,0\n"
        "2026-10-31,tiktok,neon-drift-rogue-circuit,pack5_tiktok,72000,2400,30\n"
        "2026-11-01,discord,neon-drift-rogue-circuit,pack5_discord,9000,300,0\n"
        "2026-11-02,reddit,neon-drift-rogue-circuit,pack5_reddit,17000,450,0\n"
    )


def import_social_directory(
    db: Session, directory: Path | None = None, actor: str = "system"
) -> dict:
    folder = directory or settings.social_csv_path
    if not folder.exists():
        return {"ok": True, "files": 0, "imported": 0, "updated": 0, "skipped": 0, "errors": []}
    total = {"ok": True, "files": 0, "imported": 0, "updated": 0, "skipped": 0, "errors": []}
    for path in sorted(folder.glob("*.csv")):
        if re.match(r"^\d{8}_\d{6}_", path.name):
            continue
        try:
            result = import_social_path(db, path, actor)
            total["files"] += 1
            for key in ("imported", "updated", "skipped"):
                total[key] += result.get(key, 0)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            total["errors"].append(f"{path.name}: {type(exc).__name__}")
    return total
