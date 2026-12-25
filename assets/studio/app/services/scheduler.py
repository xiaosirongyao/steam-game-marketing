from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.services.analytics import generate_weekly_report
from app.services.pipeline import (
    process_new_assets,
    publish_due,
    recover_stale_publishing,
)
from app.services.state import get_state, is_paused, set_state
from app.utils import utcnow

log = logging.getLogger(__name__)

_thread: threading.Thread | None = None
_stop = threading.Event()
_lock = threading.Lock()


def _parse_dt(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", ""))
    except ValueError:
        return None


def maybe_scan(db: Session) -> dict | None:
    if not settings.auto_scan_enabled:
        return None
    last = _parse_dt(get_state(db, "last_scan_at"))
    now = utcnow()
    if last and (now - last).total_seconds() < settings.scan_interval_seconds:
        return None
    return process_new_assets(db)


def maybe_weekly_report(db: Session) -> dict | None:
    if not settings.auto_weekly_report:
        return None
    now = utcnow()
    if now.weekday() != 0 or now.hour < 9:
        return None
    last = _parse_dt(get_state(db, "last_weekly_report"))
    if last and last.date() == now.date():
        return None
    report = generate_weekly_report(db)
    return {"report_id": report.id, "week_start": report.week_start.isoformat()}


def tick(db: Session, force_scan: bool = False, force_publish: bool = False) -> dict:
    if not _lock.acquire(blocking=False):
        return {"skipped": "scheduler busy"}
    try:
        now = utcnow()
        set_state(db, "scheduler_started_at", now.isoformat())
        db.commit()
        result: dict = {"at": now.isoformat()}
        if is_paused(db):
            result["skipped"] = "系统已暂停，自动任务不执行"
            return result
        result["recovered_stale"] = recover_stale_publishing(db)
        if force_scan:
            result["scan"] = process_new_assets(db)
        else:
            scan = maybe_scan(db)
            if scan is not None:
                result["scan"] = scan
        if settings.auto_publish or force_publish:
            result["publish"] = publish_due(db, actor="scheduler")
        report = maybe_weekly_report(db)
        if report:
            result["weekly_report"] = report
        return result
    finally:
        _lock.release()


def _loop() -> None:
    log.info("调度器已启动 (scan>=%ss, auto_publish=%s)", settings.scan_interval_seconds, settings.auto_publish)
    while not _stop.is_set():
        db = SessionLocal()
        try:
            tick(db)
        except Exception as exc:  # noqa: BLE001
            log.exception("调度器 tick 失败: %s", exc)
        finally:
            db.close()
        _stop.wait(20)


def start_scheduler() -> None:
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="steam-agent-scheduler", daemon=True)
    _thread.start()


def stop_scheduler() -> None:
    global _thread
    _stop.set()
    if _thread:
        _thread.join(timeout=5)
    _thread = None
