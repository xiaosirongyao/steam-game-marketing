from __future__ import annotations

from sqlalchemy.orm import Session

from app.config import settings
from app.models import AuditLog, SystemState


def get_state(db: Session, key: str, default: str = "") -> str:
    row = db.get(SystemState, key)
    return row.value if row else default


def set_state(db: Session, key: str, value: str) -> None:
    row = db.get(SystemState, key)
    if row is None:
        db.add(SystemState(key=key, value=value))
    else:
        row.value = value


def is_paused(db: Session) -> bool:
    if settings.emergency_pause:
        return True
    return get_state(db, "paused", "false").lower() == "true"


def pause(db: Session, paused: bool, actor: str, reason: str = "") -> None:
    set_state(db, "paused", "true" if paused else "false")
    set_state(db, "pause_reason", reason if paused else "")
    audit(db, actor, "pause" if paused else "resume", "system", "", {"reason": reason})
    db.commit()


def audit(
    db: Session,
    actor: str,
    action: str,
    target_type: str = "",
    target_id: str | int = "",
    detail: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            actor=actor,
            action=action,
            target_type=target_type,
            target_id=str(target_id),
            detail=detail or {},
        )
    )
