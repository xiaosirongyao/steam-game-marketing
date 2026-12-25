from __future__ import annotations

from sqlalchemy import select

from app.config import settings
from app.models import Feedback, FeedbackDetail


def test_discord_report_redacts_sensitive_data_and_deduplicates(client, api_headers):
    payload = {
        "source": "discord",
        "external_id": "sim-interaction-1",
        "kind": "bug",
        "summary": "Game crashes after boss. password=hunter2 email player@example.com",
        "author_id": "123456789",
        "severity": "high",
        "game_version": "0.1.3",
        "platform": "Windows PC",
        "steps": "Start boss, press parry",
        "expected": "No crash",
        "actual": "Crash",
    }
    first = client.post("/api/discord/report", json=payload, headers=api_headers)
    assert first.status_code == 200
    data = first.json()
    assert data["category"] == "bug"
    assert data["human_review"] is True
    assert data["redactions"] >= 2

    items = client.get("/api/feedback", headers=api_headers).json()["items"]
    assert len(items) == 1
    assert "hunter2" not in items[0]["message"]
    assert "player@example.com" not in items[0]["message"]

    second = client.post("/api/discord/report", json=payload, headers=api_headers)
    assert second.status_code == 200
    assert second.json()["deduplicated"] is True
    assert len(client.get("/api/feedback", headers=api_headers).json()["items"]) == 1

    detail = client.get("/api/feedback", headers=api_headers)
    assert detail.status_code == 200


def test_community_summary_and_pause(client, api_headers):
    client.post(
        "/api/discord/report",
        json={
            "external_id": "sim-summary-1",
            "kind": "support",
            "summary": "Need a human for save recovery",
            "severity": "high",
        },
        headers=api_headers,
    )
    paused = client.post(
        "/api/discord/pause",
        json={"paused": True, "reason": "maintenance", "actor": "test"},
        headers=api_headers,
    )
    assert paused.status_code == 200
    assert paused.json()["ai_paused"] is True
    assert client.get("/api/discord/settings", headers=api_headers).json()["ai_paused"] is True

    summary = client.post("/api/discord/summary", json={}, headers=api_headers)
    assert summary.status_code == 200
    data = summary.json()
    assert data["total"] >= 1
    assert data["ai_paused"] is True
    assert "手机" not in data["markdown"]
    assert "社区反馈摘要" in data["markdown"]
    assert (settings.reports_path).exists()

    client.post(
        "/api/discord/pause",
        json={"paused": False, "reason": "", "actor": "test"},
        headers=api_headers,
    )
    assert client.get("/api/discord/settings", headers=api_headers).json()["ai_paused"] is False


def test_feedback_detail_persisted(client, api_headers, db):
    client.post(
        "/api/discord/report",
        json={
            "external_id": "sim-detail-1",
            "kind": "feedback",
            "summary": "Please add key remapping",
            "author_id": "42",
        },
        headers=api_headers,
    )
    row = db.scalar(select(Feedback))
    assert row is not None
    detail = db.scalar(select(FeedbackDetail).where(FeedbackDetail.feedback_id == row.id))
    assert detail is not None and detail.kind == "feedback"
