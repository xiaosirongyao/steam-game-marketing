from __future__ import annotations

import logging
import time
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

log = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


def _make_engine():
    url = settings.database_url
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
    return create_engine(url, **kwargs)


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def wait_for_database(attempts: int = 30, delay: float = 2.0) -> None:
    for attempt in range(1, attempts + 1):
        try:
            with engine.connect() as conn:
                conn.exec_driver_sql("SELECT 1")
            return
        except Exception as exc:  # pragma: no cover - depends on external DB
            if attempt == attempts:
                raise
            log.warning("数据库尚未就绪 (%s/%s): %s", attempt, attempts, type(exc).__name__)
            time.sleep(delay)


def init_db() -> None:
    wait_for_database()
    from app import models  # noqa: F401  (register metadata)

    Base.metadata.create_all(bind=engine)
    _seed_state()
    from app.services.games import ensure_default_game

    with session_scope() as db:
        ensure_default_game(db)


def _seed_state() -> None:
    from app.models import SystemState

    defaults = {
        "paused": "false",
        "pause_reason": "",
        "last_scan_at": "",
        "last_publish_at": "",
        "last_weekly_report": "",
        "scheduler_started_at": "",
    }
    with session_scope() as db:
        for key, value in defaults.items():
            if db.get(SystemState, key) is None:
                db.add(SystemState(key=key, value=value))
