from __future__ import annotations

import re
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.constants import PLATFORM_LABELS
from app.models import (
    ContentPack,
    DailyReport,
    Feedback,
    Game,
    Post,
    SocialMetric,
    SteamMetric,
    WeeklyReport,
)
from app.services.insights import generate_insights
from app.utils import utcnow

_PACK_RE = re.compile(r"pack(\d+)_", re.I)


def _pct(part: float, whole: float) -> float:
    return round((part / whole) * 100, 2) if whole else 0.0


def _bounds_from_days(days: int) -> tuple[date, date]:
    today = utcnow().date()
    days = max(1, min(int(days), 365))
    return today - timedelta(days=days - 1), today


def _filters(game_id, platform, content):
    return game_id or "", platform or "", content or ""


def _aggregate(
    db: Session,
    start: date,
    end: date,
    game_id: str | None = None,
    platform: str | None = None,
    content: str | None = None,
) -> dict:
    steam_stmt = select(SteamMetric).where(
        SteamMetric.date >= start, SteamMetric.date <= end
    )
    social_stmt = select(SocialMetric).where(
        SocialMetric.date >= start, SocialMetric.date <= end
    )
    if game_id:
        steam_stmt = steam_stmt.where(SteamMetric.game_id == game_id)
        social_stmt = social_stmt.where(SocialMetric.game_id == game_id)
    if platform:
        steam_stmt = steam_stmt.where(SteamMetric.utm_source == platform)
        social_stmt = social_stmt.where(SocialMetric.platform == platform)
    if content:
        steam_stmt = steam_stmt.where(SteamMetric.utm_content == content)
        social_stmt = social_stmt.where(SocialMetric.content_id == content)

    steam_rows = db.scalars(steam_stmt).all()
    social_rows = db.scalars(social_stmt).all()
    social_available = bool(social_rows)

    totals = {
        "tracked_visits": sum(r.tracked_visits for r in steam_rows) if steam_rows and all(r.tracked_visits is not None for r in steam_rows) else None,
        "visits": sum(r.visits for r in steam_rows),
        "wishlists": sum(r.wishlists for r in steam_rows),
        "purchases": sum(r.purchases for r in steam_rows),
        "revenue": round(sum(r.revenue for r in steam_rows), 2),
        "impressions": sum(r.impressions for r in social_rows) if social_available else None,
        "social_clicks": sum(r.clicks for r in social_rows) if social_available else None,
        "spend": round(sum(r.spend for r in social_rows), 2) if social_available else None,
        "social_available": social_available,
    }
    totals["tracked_rate"] = _pct(totals["wishlists"], totals["tracked_visits"]) if totals["tracked_visits"] else None
    totals["wishlist_rate"] = _pct(totals["wishlists"], totals["visits"])
    totals["purchase_rate"] = _pct(totals["purchases"], totals["visits"])
    totals["click_to_steam_rate"] = (
        _pct(totals["visits"], totals["social_clicks"])
        if social_available and totals["social_clicks"] else None
    )
    if social_available and totals["spend"] and totals["purchases"]:
        totals["cac"] = round(totals["spend"] / totals["purchases"], 2)
    else:
        totals["cac"] = None
    if social_available and totals["spend"] and totals["wishlists"]:
        totals["cost_per_wishlist"] = round(totals["spend"] / totals["wishlists"], 2)
    else:
        totals["cost_per_wishlist"] = None

    by_platform: dict[str, dict] = {}
    by_campaign: dict[str, dict] = {}
    by_content: dict[str, dict] = {}
    daily: dict[str, dict] = {}

    def ensure(bucket, key, with_social=False):
        node = bucket.setdefault(
            key,
            {
                "visits": 0, "wishlists": 0, "purchases": 0, "revenue": 0.0,
                "impressions": 0, "clicks": 0, "spend": 0.0,
                "has_social": False, "has_steam": False,
            },
        )
        if with_social:
            node["has_social"] = True
        else:
            node["has_steam"] = True
        return node

    for row in steam_rows:
        p = row.utm_source or "(direct)"
        c = row.utm_campaign or "(none)"
        ct = row.utm_content or "(none)"
        day = row.date.isoformat()
        for bucket, key in ((by_platform, p), (by_campaign, c), (by_content, ct), (daily, day)):
            node = ensure(bucket, key)
            node["visits"] += row.visits
            node["wishlists"] += row.wishlists
            node["purchases"] += row.purchases
            node["revenue"] = round(node["revenue"] + row.revenue, 2)

    for row in social_rows:
        p = row.platform or "(none)"
        c = row.campaign or "(none)"
        ct = row.content_id or "(none)"
        day = row.date.isoformat()
        for bucket, key in ((by_platform, p), (by_campaign, c), (by_content, ct), (daily, day)):
            node = ensure(bucket, key, with_social=True)
            node["impressions"] += row.impressions
            node["clicks"] += row.clicks
            node["spend"] = round(node["spend"] + row.spend, 2)

    def finish(mapping: dict[str, dict], sort_key="wishlists") -> list[dict]:
        items = []
        for key, value in mapping.items():
            item = {"key": key, **value}
            item["wishlist_rate"] = _pct(value["wishlists"], value["visits"])
            item["click_rate"] = _pct(value["clicks"], value["impressions"]) if value["impressions"] else None
            item["click_to_steam_rate"] = _pct(value["visits"], value["clicks"]) if value["clicks"] else None
            items.append(item)
        items.sort(key=lambda x: (x.get(sort_key) or 0, x.get("visits") or 0), reverse=True)
        return items

    pack_ids = {
        int(m.group(1)) for key in by_content if (m := _PACK_RE.search(key))
    }
    packs = {}
    if pack_ids:
        for pack in db.scalars(select(ContentPack).where(ContentPack.id.in_(pack_ids))):
            packs[pack.id] = pack
    content_attribution = []
    for key, value in by_content.items():
        match = _PACK_RE.search(key)
        pack = packs.get(int(match.group(1))) if match else None
        content_attribution.append(
            {
                "utm_content": key,
                "pack_id": pack.id if pack else None,
                "title": pack.title if pack else "",
                **value,
                "wishlist_rate": _pct(value["wishlists"], value["visits"]),
            }
        )
    content_attribution.sort(key=lambda x: (x["wishlists"], x["visits"]), reverse=True)

    weekly: dict[date, dict] = {}
    for row in steam_rows:
        week_start = row.date - timedelta(days=row.date.weekday())
        node = weekly.setdefault(
            week_start, {"week_start": week_start, "visits": 0, "wishlists": 0, "purchases": 0}
        )
        node["visits"] += row.visits
        node["wishlists"] += row.wishlists
        node["purchases"] += row.purchases
    weekly_trend = []
    for key in sorted(weekly):
        node = weekly[key]
        node["week_start"] = key.isoformat()
        node["week_end"] = (key + timedelta(days=6)).isoformat()
        node["wishlist_rate"] = _pct(node["wishlists"], node["visits"])
        weekly_trend.append(node)

    post_counts = [
        {"platform": platform, "status": status, "count": count}
        for platform, status, count in db.execute(
            select(Post.platform, Post.status, func.count(Post.id)).group_by(Post.platform, Post.status)
        ).all()
    ]
    feedback_counts = [
        {"category": category, "count": count}
        for category, count in db.execute(
            select(Feedback.category, func.count(Feedback.id)).group_by(Feedback.category)
        ).all()
    ]
    games = [
        {"game_id": g.game_id, "name": g.name, "steam_app_id": g.steam_app_id}
        for g in db.scalars(select(Game).order_by(Game.name)).all()
    ]
    platforms = sorted(set(by_platform) | set(PLATFORM_LABELS))
    contents = [x["utm_content"] for x in content_attribution]

    data_quality = [
        "社交媒体点击量不等于 Steam 有效访问量；本报告不把二者相加。",
        "Steam 归因是聚合近似值，不是逐用户归因；不要把全部新增愿望单都归因给社交媒体。",
    ]
    if not social_available:
        data_quality.append("未导入社交媒体曝光/点击/花费数据：曝光、点击与 CAC 显示为 N/A。")
    if not steam_rows:
        data_quality.append("本期没有 Steam UTM 数据：愿望单与转化率无法计算。")
    if social_available and totals["spend"] == 0:
        data_quality.append("社交数据花费为 0 或未填写：CAC 不适用，不能等同于免费获客。")

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "filters": {"game_id": game_id or "", "platform": platform or "", "content": content or ""},
        "totals": totals,
        "by_platform": finish(by_platform),
        "by_source": finish(by_platform),  # backward compatibility
        "by_campaign": finish(by_campaign)[:20],
        "content_attribution": content_attribution[:20],
        "daily": [
            {"date": key, **daily[key], "wishlist_rate": _pct(daily[key]["wishlists"], daily[key]["visits"])}
            for key in sorted(daily)
        ],
        "weekly_trend": weekly_trend,
        "post_counts": post_counts,
        "feedback_counts": feedback_counts,
        "available_games": games,
        "available_platforms": platforms,
        "available_content": contents,
        "data_quality": data_quality,
    }


def analytics_summary(
    db: Session,
    days: int = 28,
    game_id: str | None = None,
    platform: str | None = None,
    content: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict:
    start, end = _bounds_from_days(days)
    if start_date:
        start = start_date
    if end_date:
        end = end_date
    summary = _aggregate(db, start, end, game_id, platform, content)
    summary["days"] = (end - start).days + 1
    latest = db.scalar(select(WeeklyReport).order_by(WeeklyReport.week_start.desc()))
    summary["latest_report"] = (
        {
            "id": latest.id,
            "week_start": latest.week_start.isoformat(),
            "week_end": latest.week_end.isoformat(),
            "strategy": latest.strategy,
        }
        if latest
        else None
    )
    summary["platform_labels"] = PLATFORM_LABELS
    return summary


def _strategy(metrics: dict) -> dict:
    insights = generate_insights(metrics, use_ai=False)
    return {
        "focus": insights["findings"][0] if insights.get("findings") else "数据不足。",
        "recommended_cadence": {
            "x": 3, "youtube_shorts": 1, "tiktok": 2,
        },
        "experiments": insights.get("recommended_tests", []),
        "warnings": insights.get("warnings", []),
        "insights": insights,
        "based_on": {
            "visits": metrics["totals"]["visits"],
            "wishlists": metrics["totals"]["wishlists"],
            "best_platform": insights.get("best_platform"),
        },
    }


def _markdown(title: str, start: date, end: date, metrics: dict, insights: dict, language: str = "zh") -> str:
    t = metrics["totals"]
    def show(value, suffix=""):
        return "N/A" if value is None else f"{value}{suffix}"
    if language == "en":
        heading="Daily" if start==end else "Weekly"
        rows=[f"# {heading} marketing report · {start} – {end}","",
              f"- Impressions {show(t['impressions'])} · Social clicks {show(t['social_clicks'])}",
              f"- Total visits {t['visits']} · Tracked visits {show(t['tracked_visits'])}",
              f"- Attributed wishlists {t['wishlists']} · Per tracked visit {show(t['tracked_rate'], '%')}",
              f"- Purchases {t['purchases']} · Cost per wishlist {show(t['cost_per_wishlist'])}",
              "", "| Channel | Total visits | Wishlists | Purchases |","|---|---:|---:|---:|"]
        for item in metrics['by_platform']:
            rows.append(f"| {item['key']} | {item['visits']} | {item['wishlists']} | {item['purchases']} |")
        rows.extend(["","## Content",""])
        for item in metrics["content_attribution"]:
            rows.append(f"- {item['utm_content']} · {item['visits']} visits · {item['wishlists']} wishlists")
        rows.extend(["","## Next test","Compare two openings on the same channel using different UTM content IDs. Allow four days for conversions to settle. These counts cover attributable activity only."])
        return "\n".join(rows)
    lines = [
        f"# {title} {start} → {end}",
        "",
        "## 核心指标",
        f"- 社交媒体曝光：**{show(t.get('impressions'))}**（仅当有社交数据）",
        f"- 社交媒体链接点击：**{show(t.get('social_clicks'))}**（不等于 Steam 访问）",
        f"- Steam 总访问量：**{t['visits']}**",
        f"- Steam 跟踪访问量 **{show(t['tracked_visits'])}**",
        f"- Steam 可归因愿望单：**{t['wishlists']}**（访问→愿望单 {t['wishlist_rate']}%）",
        f"- 购买：**{t['purchases']}**，收入：**{t['revenue']}**",
        f"- 获客成本 CAC：**{show(t.get('cac'))}**（花费/购买，仅数据齐全时）",
        "",
        "## 平台表现",
        "",
        "| 平台 | 曝光 | 点击 | Steam 访问 | 愿望单 | 访问→愿望单 | 花费 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in metrics["by_platform"][:12]:
        lines.append(
            f"| {row['key']} | {show(row['impressions'])} | {show(row['clicks'])} | "
            f"{row['visits']} | {row['wishlists']} | {row['wishlist_rate']}% | "
            f"{show(row['spend'])} |"
        )
    lines += ["", "## 内容归因", ""]
    if metrics["content_attribution"]:
        lines += ["| UTM content | 内容包 | Steam 访问 | 愿望单 | 曝光 | 点击 |",
                  "|---|---|---:|---:|---:|---:|"]
        for row in metrics["content_attribution"][:12]:
            label = f"#{row['pack_id']} {row['title'][:35]}" if row["pack_id"] else "-"
            lines.append(
                f"| {row['utm_content']} | {label} | {row['visits']} | "
                f"{row['wishlists']} | {show(row['impressions'])} | {show(row['clicks'])} |"
            )
    else:
        lines.append("暂无内容归因数据。")
    lines += ["", "## 每周愿望单趋势（仅有数据时）", ""]
    if metrics["weekly_trend"]:
        lines += ["| 周开始 | 访问 | 愿望单 | 转化率 |", "|---|---:|---:|---:|"]
        for row in metrics["weekly_trend"]:
            lines.append(
                f"| {row['week_start']} | {row['visits']} | {row['wishlists']} | {row['wishlist_rate']}% |"
            )
    else:
        lines.append("无连续周数据，暂不绘制趋势。")
    lines += ["", "## 下周策略", ""]
    findings = insights.get("findings", [])
    if findings:
        lines.append(f"- 重点：{findings[0]}")
    for finding in findings[1:]:
        lines.append(f"- 观察：{finding}")
    lines += ["", "## AI/规则分析", ""]
    for finding in findings:
        lines.append(f"- {finding}")
    lines += ["", "### 建议测试", *[f"- {x}" for x in insights.get("recommended_tests", [])]]
    lines += ["", "## 数据口径与风险", *[f"- {x}" for x in insights.get("warnings", [])]]
    lines += ["", "### 数据质量", *[f"- {x}" for x in metrics.get("data_quality", [])]]
    lines += ["", f"_分析提供方：{insights.get('provider', 'heuristic')}_"]
    return "\n".join(lines) + "\n"


def generate_daily_report(db: Session, day: date | None = None, game_id: str | None = None, language: str | None = None) -> DailyReport:
    from app.services.state import audit, set_state

    day = day or utcnow().date()
    metrics = _aggregate(db, day, day, game_id=game_id)
    insights = generate_insights(metrics, use_ai=False)
    report = db.scalar(select(DailyReport).where(DailyReport.day == day))
    if report is None:
        report = DailyReport(day=day)
        db.add(report)
    report.game_id = game_id or ""
    report.summary = metrics
    report.insights = insights
    report.provider = insights.get("provider", "heuristic")
    db.flush()
    settings.reports_path.mkdir(parents=True, exist_ok=True)
    path = settings.reports_path / f"daily_{day.isoformat()}.md"
    path.write_text(_markdown("每日营销报告", day, day, metrics, insights, language or settings.language), encoding="utf-8")
    set_state(db, "last_daily_report", utcnow().isoformat())
    audit(db, "system", "daily_report", "report", report.id, {"file": path.name})
    db.commit()
    return report


def generate_weekly_report(
    db: Session, week_start: date | None = None, game_id: str | None = None, language: str | None = None
) -> WeeklyReport:
    from app.services.state import audit, set_state

    today = utcnow().date()
    start = week_start or (today - timedelta(days=7))
    end = start + timedelta(days=6)
    metrics = _aggregate(db, start, end, game_id=game_id)
    insights = generate_insights(metrics, use_ai=False)
    report = db.scalar(select(WeeklyReport).where(WeeklyReport.week_start == start))
    if report is None:
        report = WeeklyReport(week_start=start, week_end=end)
        db.add(report)
    report.week_end = end
    report.summary = metrics
    report.strategy = {
        "focus": insights["findings"][0] if insights.get("findings") else "数据不足。",
        "recommended_cadence": {},
        "experiments": insights.get("recommended_tests", []),
        "warnings": insights.get("warnings", []),
        "insights": insights,
        "based_on": {
            "visits": metrics["totals"]["visits"],
            "wishlists": metrics["totals"]["wishlists"],
            "best_platform": insights.get("best_platform"),
        },
    }
    report.provider = insights.get("provider", "heuristic")
    db.flush()
    settings.reports_path.mkdir(parents=True, exist_ok=True)
    path = settings.reports_path / f"weekly_{start.isoformat()}.md"
    path.write_text(_markdown("每周营销报告", start, end, metrics, insights, language or settings.language), encoding="utf-8")
    set_state(db, "last_weekly_report", utcnow().isoformat())
    audit(db, "system", "weekly_report", "report", report.id, {"file": path.name})
    db.commit()
    return report


def generate_ai_insights(db: Session, days: int = 28, game_id: str | None = None,
                         platform: str | None = None, content: str | None = None) -> dict:
    start, end = _bounds_from_days(days)
    metrics = _aggregate(db, start, end, game_id, platform, content)
    return {"metrics": metrics, "insights": generate_insights(metrics, use_ai=True)}
