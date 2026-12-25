from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select

from app.config import settings
from app.models import DailyReport, SocialMetric, SteamMetric
from app.services.analytics import analytics_summary, generate_daily_report
from app.services.games import ensure_default_game
from app.services.insights import generate_insights
from app.utils import utcnow


def _seed(db):
    game = ensure_default_game(db)
    today = utcnow().date()
    steam = [
        SteamMetric(game_id=game.game_id, date=today, utm_source="tiktok",
                    utm_medium="social", utm_campaign="launch",
                    utm_content="pack1_tiktok", visits=500, wishlists=25,
                    purchases=3, revenue=29.97),
        SteamMetric(game_id=game.game_id, date=today - timedelta(days=1),
                    utm_source="x", utm_medium="social", utm_campaign="launch",
                    utm_content="pack1_x", visits=200, wishlists=5,
                    purchases=1, revenue=9.99),
    ]
    social = [
        SocialMetric(game_id=game.game_id, date=today, platform="tiktok",
                     campaign="launch", content_id="pack1_tiktok",
                     impressions=80000, clicks=2400, spend=30),
        SocialMetric(game_id=game.game_id, date=today - timedelta(days=1),
                     platform="x", campaign="launch", content_id="pack1_x",
                     impressions=12000, clicks=500, spend=10),
    ]
    db.add_all(steam + social)
    db.commit()
    return game


def test_combined_metrics_keep_clicks_separate_from_steam_visits(db):
    game = _seed(db)
    summary = analytics_summary(db, 28, game_id=game.game_id)
    t = summary["totals"]
    assert t["impressions"] == 92000
    assert t["social_clicks"] == 2900
    assert t["visits"] == 700
    assert t["wishlists"] == 30
    assert t["visits"] != t["social_clicks"]
    assert t["wishlist_rate"] == 4.29
    assert t["cac"] == 10.0  # 40 spend / 4 purchases
    assert any("不等于 Steam" in x for x in summary["data_quality"])
    assert summary["weekly_trend"]
    assert isinstance(summary["weekly_trend"][0]["week_start"], str)


def test_filters_platform_content_and_game(db):
    game = _seed(db)
    only_tiktok = analytics_summary(db, 28, game_id=game.game_id, platform="tiktok")
    assert only_tiktok["totals"]["visits"] == 500
    assert only_tiktok["totals"]["impressions"] == 80000
    assert only_tiktok["by_platform"][0]["key"] == "tiktok"

    by_content = analytics_summary(db, 28, content="pack1_x")
    assert by_content["totals"]["visits"] == 200
    assert by_content["totals"]["impressions"] == 12000

    unknown = analytics_summary(db, 28, game_id="does-not-exist")
    assert unknown["totals"]["visits"] == 0
    assert unknown["totals"]["impressions"] is None


def test_no_social_data_returns_na_not_zero(db):
    game = ensure_default_game(db)
    db.add(SteamMetric(game_id=game.game_id, date=utcnow().date(),
                       utm_source="discord", utm_medium="social",
                       utm_campaign="launch", utm_content="pack2_discord",
                       visits=50, wishlists=4, purchases=0, revenue=0))
    db.commit()
    summary = analytics_summary(db, 7, game_id=game.game_id)
    assert summary["totals"]["impressions"] is None
    assert summary["totals"]["social_clicks"] is None
    assert summary["totals"]["cac"] is None
    assert any("未导入社交媒体" in x for x in summary["data_quality"])


def test_daily_report_and_insights(db):
    game = _seed(db)
    report = generate_daily_report(db, game_id=game.game_id)
    assert report.day == utcnow().date()
    assert db.scalar(select(func.count(DailyReport.id))) == 1
    path = settings.reports_path / f"daily_{report.day.isoformat()}.md"
    assert path.exists()
    text = path.read_text(encoding="utf-8")
    assert "社交媒体曝光" in text
    assert "社交媒体点击量不等于 Steam" in text
    insights = generate_insights(report.summary)
    assert insights["best_platform"]
    assert insights["recommended_tests"]
