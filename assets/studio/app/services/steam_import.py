from __future__ import annotations

import csv
import html
import io
import logging
import re
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Game, SteamMetric
from app.services.games import ensure_default_game
from app.utils import utcnow

log = logging.getLogger(__name__)

ALIASES = {
    "game_id": {"game_id", "game", "游戏"},
    "date": {"date", "day", "日期"},
    "utm_source": {"utm_source", "source", "来源"},
    "utm_medium": {"utm_medium", "medium", "媒介"},
    "utm_campaign": {"utm_campaign", "campaign", "活动", "宣传活动", "广告活动"},
    "utm_content": {"utm_content", "content", "内容"},
    "tracked_visits": {"tracked_visits", "跟踪访问量", "追踪访问量"},
    "visits": {"visits", "total_visits", "total_visits_(gmt)", "visits_(gmt)", "visits(gmt)", "visits_count", "访问", "访问量", "访问量（gmt）", "访问量(gmt)", "steam_visits"},
    "wishlists": {"wishlists", "wishlist", "愿望单", "愿望单新增"},
    "purchases": {"purchases", "purchase", "购买", "购买量"},
    "revenue": {"revenue", "sales", "收入", "销售额"},
}


def _normalize_header(value: str) -> str:
    return re.sub(r"[\s\-]+", "_", (value or "").strip().lower().lstrip("\ufeff"))


def _map_headers(headers: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    normalized = {_normalize_header(h): h for h in headers}
    for field, aliases in ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[field] = normalized[alias]
                break
    missing = {"date"} - set(mapping)
    if missing:
        raise ValueError(f"CSV 缺少必需列: {', '.join(sorted(missing))}")
    if not ({"visits", "tracked_visits", "wishlists", "purchases", "revenue"} & mapping.keys()):
        raise ValueError("未找到 Steam 指标列 / No Steam metric columns")
    return mapping


def _parse_int(value: str | None) -> int:
    text = (value or "").strip().replace(",", "").replace(" ", "")
    if not text or text.lower() in {"nan", "none", "-"}:
        return 0
    return int(float(text))


def _parse_float(value: str | None) -> float:
    text = (value or "").strip().replace(",", "").replace("$", "").replace("¥", "")
    if not text or text.lower() in {"nan", "none", "-"}:
        return 0.0
    return float(text)


def _parse_date(value: str) -> date:
    text = (value or "").strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%m/%d/%Y", "%Y%m%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"无法解析日期: {text!r}")


def _infer_game_id(db: Session, filename: str) -> str | None:
    match = re.search(r"utm[_-](\d{5,10})[_-]", filename, re.IGNORECASE)
    if not match:
        return None
    game = db.scalar(select(Game).where(Game.steam_app_id == match.group(1)))
    return game.game_id if game else None


def import_csv_bytes(
    db: Session, raw: bytes, filename: str = "upload.csv", actor: str = "system",
    game_id: str | None = None,
) -> dict:
    from app.services.state import audit

    default_game = ensure_default_game(db)
    match = re.search(r"utm[_-](\d{1,10})[_-]", filename, re.IGNORECASE)
    if settings.desktop_auth and match and match[1] != settings.steam_app_id:
        raise ValueError("AppID 不符 / CSV belongs to a different Steam AppID")
    resolved_game = (game_id or _infer_game_id(db, filename) or default_game.game_id)[:80]

    settings.steam_csv_path.mkdir(parents=True, exist_ok=True)
    stamp = utcnow().strftime("%Y%m%d_%H%M%S_%f")
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", filename)[:80] or "upload.csv"
    archive = settings.steam_csv_path / f"{stamp}_{safe_name}"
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
    aggregated: dict[tuple, dict] = {}
    for line_no, row in enumerate(reader, start=2):
        try:
            day = _parse_date(row.get(mapping["date"], ""))
            source = html.unescape((row.get(mapping.get("utm_source", ""), "") or "").strip())[:120]
            medium = html.unescape((row.get(mapping.get("utm_medium", ""), "") or "").strip())[:120]
            campaign = html.unescape((row.get(mapping.get("utm_campaign", ""), "") or "").strip())[:160]
            content = html.unescape((row.get(mapping.get("utm_content", ""), "") or "").strip())[:160]
            row_game = (row.get(mapping.get("game_id", ""), "") or "").strip()[:80] or resolved_game
            if settings.desktop_auth and row_game != default_game.game_id:
                raise ValueError("Game ID mismatch / 游戏编号不符")
            metrics = {
                "tracked_visits": _parse_int(row.get(mapping.get("tracked_visits", ""), "")),
                "visits": _parse_int(row.get(mapping.get("visits", ""), "")),
                "wishlists": _parse_int(row.get(mapping.get("wishlists", ""), "")),
                "purchases": _parse_int(row.get(mapping.get("purchases", ""), "")),
                "revenue": _parse_float(row.get(mapping.get("revenue", ""), "")),
            }
            if any(value < 0 for value in metrics.values()):
                raise ValueError("指标不能为负数")
        except (ValueError, TypeError) as exc:
            errors.append(f"第 {line_no} 行: {exc}")
            skipped += 1
            continue

        key = (row_game, day, source, medium, campaign, content)
        bucket = aggregated.setdefault(key, {"tracked_visits": 0, "visits": 0, "wishlists": 0, "purchases": 0, "revenue": 0.0})
        for metric, value in metrics.items():
            bucket[metric] += value

    for (row_game, day, source, medium, campaign, content), metrics in aggregated.items():
        if "tracked_visits" not in mapping:
            metrics["tracked_visits"] = None
        existing = db.scalar(
            select(SteamMetric).where(
                SteamMetric.game_id == row_game,
                SteamMetric.date == day,
                SteamMetric.utm_source == source,
                SteamMetric.utm_medium == medium,
                SteamMetric.utm_campaign == campaign,
                SteamMetric.utm_content == content,
            )
        )
        if existing:
            for key, value in metrics.items():
                setattr(existing, key, value)
            existing.imported_at = utcnow()
            updated += 1
        else:
            db.add(
                SteamMetric(
                    game_id=row_game,
                    date=day,
                    utm_source=source,
                    utm_medium=medium,
                    utm_campaign=campaign,
                    utm_content=content,
                    imported_at=utcnow(),
                    **metrics,
                )
            )
            imported += 1

    db.commit()
    result = {
        "ok": True,
        "filename": archive.name,
        "game_id": resolved_game,
        "imported": imported,
        "updated": updated,
        "skipped": skipped,
        "errors": errors[:20],
        "rows": imported + updated,
    }
    audit(
        db, actor, "steam_csv_imported", "steam_metrics", archive.name[:80],
        {k: result[k] for k in ("imported", "updated", "skipped")},
    )
    db.commit()
    log.info("Steam CSV 导入: 新增=%s 更新=%s 跳过=%s", imported, updated, skipped)
    return result


def import_csv_path(
    db: Session, path: Path, actor: str = "system", game_id: str | None = None
) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"CSV 不存在: {path}")
    return import_csv_bytes(db, path.read_bytes(), path.name, actor, game_id=game_id)


def import_directory(db: Session, directory: Path | None = None, actor: str = "system") -> dict:
    folder = directory or settings.steam_csv_path
    if not folder.exists():
        return {"ok": True, "files": 0, "imported": 0, "updated": 0, "skipped": 0, "errors": []}
    total = {"ok": True, "files": 0, "imported": 0, "updated": 0, "skipped": 0, "errors": []}
    for path in sorted(folder.glob("*.csv")):
        if re.match(r"^\d{8}_\d{6}_", path.name):
            continue
        if "country" in path.name.lower():
            total["errors"].append(f"{path.name}: skipped country report (no date column)")
            continue
        if any(word in path.name.lower() for word in ("demo", "sample")):
            total["errors"].append(f"{path.name}: skipped demo/sample file")
            continue
        try:
            result = import_csv_path(db, path, actor)
            total["files"] += 1
            for key in ("imported", "updated", "skipped"):
                total[key] += result.get(key, 0)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            total["errors"].append(f"{path.name}: {type(exc).__name__}")
    return total


def demo_csv_text() -> str:
    return (
        "date,utm_source,utm_medium,utm_campaign,utm_content,visits,wishlists,purchases,revenue\n"
        "2026-10-27,x,social,my-indie-game,pack1_x,120,6,0,0\n"
        "2026-10-27,youtube_shorts,social,my-indie-game,pack1_youtube_shorts,340,18,1,9.99\n"
        "2026-10-28,tiktok,social,my-indie-game,pack1_tiktok,510,25,2,19.98\n"
        "2026-10-28,discord,social,my-indie-game,pack1_discord,80,7,0,0\n"
        "2026-10-29,reddit,social,my-indie-game,pack1_reddit,210,11,1,9.99\n"
        "2026-10-30,x,social,my-indie-game,pack1_x,95,4,0,0\n"
        "2026-10-30,youtube_shorts,social,my-indie-game,pack1_youtube_shorts,410,22,2,19.98\n"
        "2026-10-31,tiktok,social,my-indie-game,pack1_tiktok,630,31,3,29.97\n"
        "2026-11-01,discord,social,my-indie-game,pack1_discord,65,5,0,0\n"
        "2026-11-02,reddit,social,my-indie-game,pack1_reddit,180,9,1,9.99\n"
    )
