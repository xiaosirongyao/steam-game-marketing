from __future__ import annotations

from datetime import date
from pathlib import Path

from sqlalchemy import func, select

from app.config import settings
from app.models import Game, SteamMetric
from app.services.analytics import analytics_summary, generate_weekly_report
from app.services.steam_import import demo_csv_text, import_csv_bytes


def test_csv_import_and_upsert(db):
    raw = demo_csv_text().encode("utf-8")
    first = import_csv_bytes(db, raw, "demo.csv", "tester")
    assert first["imported"] >= 10
    assert first["skipped"] == 0
    count = db.scalar(select(func.count(SteamMetric.id)))
    assert count == first["imported"]

    second = import_csv_bytes(db, raw, "demo.csv", "tester")
    assert second["updated"] == first["imported"]
    assert second["imported"] == 0
    assert db.scalar(select(func.count(SteamMetric.id))) == count


def test_csv_import_rejects_bad_headers(db):
    try:
        import_csv_bytes(db, b"foo,bar\n1,2\n", "bad.csv", "tester")
    except ValueError as exc:
        assert "date" in str(exc)
    else:
        raise AssertionError("should reject missing date column")


def test_steamworks_chinese_csv_aggregates_device_rows_and_infers_game(db):
    game = db.scalar(select(Game).where(Game.game_id == "example-game"))
    if game is None:
        game = Game(game_id="example-game", name="Example Game")
        db.add(game)
    game.steam_app_id = "9876543"
    game.store_url = "https://store.steampowered.com/app/9876543/"
    db.commit()
    raw = (
        "日期,来源,宣传活动,媒介,内容,关键词,设备类型,访问量（GMT）,可信任的访问量,"
        "跟踪访问量,再度访问量,愿望单,购买,激活\n"
        "2026-04-18,SteamDB,,,,,桌面设备,5,3,2,0,1,0,0\n"
        "2026-04-18,SteamDB,,,,,移动设备,7,7,7,1,1,0,0\n"
    ).encode("utf-8")
    result = import_csv_bytes(
        db, raw, "utm_9876543_all_20260101_20261125_daily.csv", "tester"
    )
    assert result["game_id"] == "example-game"
    assert result["rows"] == 1
    metric = db.scalar(
        select(SteamMetric).where(SteamMetric.game_id == "example-game")
    )
    assert metric is not None
    assert metric.visits == 12
    assert metric.tracked_visits == 9
    assert metric.wishlists == 2


def test_summary_and_report(db):
    import_csv_bytes(db, demo_csv_text().encode("utf-8"), "demo.csv", "tester")
    summary = analytics_summary(db, 28, start_date=date(2026,10,25), end_date=date(2026,11,3))
    assert summary["totals"]["visits"] > 0
    assert summary["totals"]["wishlists"] > 0
    assert summary["by_source"]
    assert summary["content_attribution"][0]["utm_content"]

    report = generate_weekly_report(db, date(2026, 9, 28))
    assert report.id
    assert report.strategy["focus"]
    assert report.summary["totals"]["visits"] >= 0
    path = settings.reports_path / "weekly_2026-09-28.md"
    assert path.exists()
    assert "下周策略" in path.read_text(encoding="utf-8")

    second = generate_weekly_report(db, date(2026, 9, 28))
    assert second.id == report.id
