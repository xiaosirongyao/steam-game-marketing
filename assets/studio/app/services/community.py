from __future__ import annotations

import logging
import re
from datetime import date, datetime, time, timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Feedback, FeedbackDetail
from app.services.state import audit, get_state, set_state
from app.utils import truncate, utcnow

log = logging.getLogger(__name__)

_KIND_CATEGORY = {
    "bug": "bug",
    "feedback": "idea",
    "suggestion": "idea",
    "support": "support",
    "question": "question",
}

_SECRET_PATTERNS = [
    (re.compile(r"\b[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{20,}\b"), "[DISCORD_TOKEN_REDACTED]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[AWS_KEY_REDACTED]"),
    (re.compile(r"(?i)\b(password|passwd|token|api[_-]?key|secret)\s*[:=]\s*[^\s,;]+"), r"\1=[REDACTED]"),
    (re.compile(r"(?i)([?&](?:token|key|secret|password)=)[^&\s]+"), r"\1[REDACTED]"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[EMAIL_REDACTED]"),
    (re.compile(r"(?<!\d)\+?\d[\d\s\-]{8,}\d(?!\d)"), "[PHONE_REDACTED]"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "[IP_REDACTED]"),
]


def sanitize_text(value: str | None, limit: int = 3800) -> tuple[str, int]:
    text = (value or "").strip()
    redactions = 0
    for pattern, replacement in _SECRET_PATTERNS:
        text, count = pattern.subn(replacement, text)
        redactions += count
    return truncate(text, limit), redactions


def category_for(kind: str) -> str:
    return _KIND_CATEGORY.get((kind or "").lower(), "other")


def priority_for(kind: str, severity: str) -> str:
    sev = (severity or "normal").lower()
    if sev in {"critical", "high"}:
        return "high"
    if kind == "support":
        return "high"
    return "normal"


def create_report(
    db: Session,
    *,
    source: str = "discord",
    external_id: str,
    kind: str,
    summary: str,
    author_id: str = "",
    severity: str = "normal",
    game_version: str = "",
    platform: str = "",
    steps: str = "",
    expected: str = "",
    actual: str = "",
    extra: dict | None = None,
) -> dict:
    from app.security import hash_author

    existing = db.scalar(
        select(Feedback).where(
            Feedback.source == source[:40], Feedback.external_id == external_id[:160]
        )
    ) if external_id else None
    if existing:
        return {
            "ok": True, "id": existing.id, "deduplicated": True,
            "category": existing.category, "status": existing.status,
        }

    cleaned = {}
    total_redactions = 0
    for key, value, limit in (
        ("summary", summary, 2000),
        ("steps", steps, 2500),
        ("expected", expected, 1200),
        ("actual", actual, 1200),
        ("game_version", game_version, 80),
        ("platform", platform, 80),
    ):
        cleaned[key], count = sanitize_text(value, limit)
        total_redactions += count

    category = category_for(kind)
    message = cleaned["summary"] or "(no summary)"
    detail_message = message
    if cleaned["actual"]:
        detail_message += f"\nActual: {cleaned['actual']}"
    row = Feedback(
        source=source[:40],
        external_id=external_id[:160],
        category=category,
        author_hash=hash_author(author_id) if author_id else "",
        message=detail_message[:4000],
        status="open",
    )
    db.add(row)
    db.flush()
    detail = FeedbackDetail(
        feedback_id=row.id,
        kind=(kind or "other")[:40],
        severity=(severity or "normal")[:20],
        game_version=cleaned["game_version"],
        platform=cleaned["platform"],
        steps=cleaned["steps"],
        expected=cleaned["expected"],
        actual=cleaned["actual"],
        extra={**(extra or {}), "redactions": total_redactions},
        priority=priority_for(kind, severity),
    )
    db.add(detail)
    audit(
        db, "discord-bot", "community_report", "feedback", row.id,
        {"kind": kind, "category": category, "priority": detail.priority,
         "redactions": total_redactions},
    )
    db.commit()
    return {
        "ok": True,
        "id": row.id,
        "deduplicated": False,
        "category": category,
        "priority": detail.priority,
        "redactions": total_redactions,
        "status": "open",
        "human_review": category in {"bug", "support"},
    }


def discord_settings(db: Session) -> dict:
    return {
        "ai_paused": get_state(db, "discord_ai_paused", "false").lower() == "true",
        "pause_reason": get_state(db, "discord_pause_reason", ""),
        "paused_by": get_state(db, "discord_pause_by", ""),
        "paused_at": get_state(db, "discord_paused_at", ""),
    }


def set_discord_paused(db: Session, paused: bool, actor: str, reason: str = "") -> dict:
    set_state(db, "discord_ai_paused", "true" if paused else "false")
    set_state(db, "discord_pause_reason", reason if paused else "")
    set_state(db, "discord_pause_by", actor if paused else "")
    set_state(db, "discord_paused_at", utcnow().isoformat() if paused else "")
    audit(db, actor, "discord_ai_pause" if paused else "discord_ai_resume", "discord", "", {"reason": reason})
    db.commit()
    return discord_settings(db)


def daily_summary(db: Session, day: date | None = None) -> dict:
    day = day or utcnow().date()
    start = datetime.combine(day, time.min)
    end = start + timedelta(days=1)
    rows = db.scalars(
        select(Feedback)
        .where(Feedback.created_at >= start, Feedback.created_at < end)
        .order_by(Feedback.created_at.desc())
    ).all()
    by_category: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for row in rows:
        by_category[row.category] = by_category.get(row.category, 0) + 1
        by_status[row.status] = by_status.get(row.status, 0) + 1

    open_rows = db.scalars(
        select(Feedback)
        .where(Feedback.status.in_(("open", "triaged")))
        .order_by(Feedback.created_at.desc())
        .limit(50)
    ).all()
    details = {
        d.feedback_id: d
        for d in db.scalars(
            select(FeedbackDetail).where(
                FeedbackDetail.feedback_id.in_([r.id for r in open_rows] or [-1])
            )
        ).all()
    }
    high_priority = []
    for row in open_rows:
        detail = details.get(row.id)
        if detail and detail.priority == "high":
            high_priority.append(
                {"id": row.id, "category": row.category, "kind": detail.kind,
                 "message": truncate(row.message, 300)}
            )
    settings_state = discord_settings(db)
    summary = {
        "date": day.isoformat(),
        "total": len(rows),
        "by_category": by_category,
        "by_status": by_status,
        "open_total": db.scalar(
            select(func.count(Feedback.id)).where(Feedback.status == "open")
        ) or 0,
        "high_priority": high_priority[:10],
        "ai_paused": settings_state["ai_paused"],
        "pause_reason": settings_state["pause_reason"],
        "generated_at": utcnow().isoformat() + "Z",
    }
    lines = [
        f"# Discord 社区反馈摘要 {day.isoformat()}",
        "",
        f"- 当日新反馈：**{len(rows)}**",
        f"- 当前未处理：**{summary['open_total']}**",
        f"- AI 自动回复暂停：**{'是' if settings_state['ai_paused'] else '否'}**"
        + (f"（{settings_state['pause_reason']}）" if settings_state["pause_reason"] else ""),
        "",
        "## 分类",
    ]
    for name, count in sorted(by_category.items(), key=lambda x: -x[1]):
        lines.append(f"- {name}: {count}")
    if not by_category:
        lines.append("- 无")
    lines += ["", "## 高优先级待处理"]
    if high_priority:
        for item in high_priority:
            lines.append(f"- #{item['id']} [{item['kind']}] {item['message']}")
    else:
        lines.append("- 无")
    lines += ["", f"_生成于 {summary['generated_at']}；敏感信息已在入库时脱敏。_"]
    markdown = "\n".join(lines) + "\n"
    settings.reports_path.mkdir(parents=True, exist_ok=True)
    path = settings.reports_path / f"discord_daily_{day.isoformat()}.md"
    path.write_text(markdown, encoding="utf-8")
    return {**summary, "markdown": markdown, "path": str(path)}
