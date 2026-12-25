from __future__ import annotations

from sqlalchemy import func, select

from app.models import SocialMetric
from app.services.social_import import demo_social_csv, import_social_bytes


def test_social_import_upsert_validation_and_game_id(db):
    raw = demo_social_csv().encode("utf-8")
    first = import_social_bytes(db, raw, "social.csv", "tester")
    assert first["imported"] == 10
    assert first["skipped"] == 0
    count = db.scalar(select(func.count(SocialMetric.id)))
    assert count == 10
    row = db.scalar(select(SocialMetric))
    assert row is not None
    assert row.game_id  # default game seeded

    second = import_social_bytes(db, raw, "social.csv", "tester")
    assert second["updated"] == 10
    assert second["imported"] == 0
    assert db.scalar(select(func.count(SocialMetric.id))) == count


def test_social_import_rejects_missing_and_negative_data(db):
    bad = (
        "date,platform,impressions,clicks,spend\n"
        "not-a-date,tiktok,100,5,0\n"
        "2026-11-06,,100,5,0\n"
        "2026-11-06,tiktok,-1,5,0\n"
        "2026-11-06,youtube_shorts,100,5,3.5\n"
    )
    result = import_social_bytes(db, bad.encode("utf-8"), "bad.csv", "tester")
    assert result["imported"] == 1
    assert result["skipped"] == 3
    assert len(result["errors"]) == 3
