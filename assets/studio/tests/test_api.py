from __future__ import annotations

from app.config import settings
from app.utils import utcnow
from app.services.steam_import import demo_csv_text


def test_healthz_is_public(client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json()["ok"] is True


def test_api_requires_key(client):
    assert client.get("/api/packs").status_code == 401
    assert client.get("/api/packs", headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.get("/api/packs", headers={"X-API-Key": settings.api_key}).status_code == 200


def test_feedback_is_deduplicated(client, api_headers):
    payload = {
        "source": "discord",
        "external_id": "msg-1",
        "category": "bug",
        "message": "Parry window feels inconsistent",
        "author_id": "123",
    }
    first = client.post("/api/feedback", json=payload, headers=api_headers)
    second = client.post("/api/feedback", json=payload, headers=api_headers)
    assert first.status_code == 200
    assert first.json()["deduplicated"] is False
    assert second.json()["deduplicated"] is True
    items = client.get("/api/feedback", headers=api_headers).json()["items"]
    assert len(items) == 1
    assert items[0]["category"] == "bug"


def test_scan_approve_and_publish_via_api(client, api_headers):
    settings.assets_path.mkdir(parents=True, exist_ok=True)
    (settings.assets_path / "api_asset.md").write_text(
        "- Reflecting bullets feels rewarding and readable\n", encoding="utf-8"
    )
    scan = client.post("/api/scan", headers=api_headers)
    assert scan.status_code == 200
    packs = client.get("/api/packs", headers=api_headers).json()["items"]
    assert packs
    pack = packs[0]
    assert pack["status"] == "pending_review"

    approve = client.post(
        f"/api/packs/{pack['id']}/approve",
        json={"note": "api approval"},
        headers=api_headers,
    )
    assert approve.status_code == 200
    assert approve.json()["status"] == "approved"

    posts = client.get("/api/posts?platform=x", headers=api_headers).json()["items"]
    post_id = posts[0]["id"]
    published = client.post(
        f"/api/posts/{post_id}/publish-now", json={}, headers=api_headers
    )
    assert published.json()["ok"] is True
    assert published.json()["status"] == "published"


def test_pause_endpoint_blocks_publish(client, api_headers):
    resp = client.post("/api/system/pause", json={"paused": True, "reason": "test"}, headers=api_headers)
    assert resp.status_code == 200
    due = client.post("/api/publish/due", headers=api_headers).json()
    assert due["ok"] is False
    client.post("/api/system/pause", json={"paused": False}, headers=api_headers)


def test_csv_upload_and_path_traversal(client, api_headers):
    files = {"file": ("demo.csv", demo_csv_text().encode("utf-8"), "text/csv")}
    resp = client.post("/api/steam/import", files=files, headers=api_headers)
    assert resp.status_code == 200
    assert resp.json()["imported"] > 0

    bad = client.post(
        "/api/steam/import", data={"path": "../secret.csv"}, headers=api_headers
    )
    assert bad.status_code == 400


def test_ai_config_endpoint_and_capability_guard(client, api_headers):
    got = client.get("/api/config/ai", headers=api_headers)
    assert got.status_code == 200
    assert "config" in got.json()

    bad = client.post(
        "/api/config/ai",
        json={
            "text_provider": "openai",
            "text_model": "gpt-4o-mini",
            "vision_provider": "openai",
            "vision_model": "text-only-model",
            "max_frames": 2,
        },
        headers=api_headers,
    )
    assert bad.status_code == 400
    assert "qwen2.5vl:3b" in bad.text

    ok = client.post(
        "/api/config/ai",
        json={
            "text_provider": "mock",
            "text_model": "mock-v1",
            "vision_provider": "mock",
            "vision_model": "mock-vision",
            "max_frames": 2,
        },
        headers=api_headers,
    )
    assert ok.status_code == 200
    assert ok.json()["config"]["vision_provider"] == "mock"


def test_scan_only_then_process_single_asset(client, api_headers):
    from app.services.media import ffmpeg_bin, run

    settings.assets_path.mkdir(parents=True, exist_ok=True)
    image = settings.assets_path / "api_phase3.png"
    proc = run(
        [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc2=size=640x360", "-frames:v", "1", str(image)],
        timeout=60,
    )
    if proc.returncode != 0:
        import pytest
        pytest.skip("FFmpeg unavailable")

    scan = client.post("/api/assets/scan", headers=api_headers)
    assert scan.status_code == 200
    assets = client.get("/api/assets", headers=api_headers).json()["items"]
    asset = next(a for a in assets if a["filename"] == "api_phase3.png")
    processed = client.post(
        f"/api/assets/{asset['id']}/process?force=true", headers=api_headers
    )
    assert processed.status_code == 200, processed.text
    pack = processed.json()["pack"]
    assert pack["status"] == "pending_review"
    assert len(pack["posts"]) == 3
    analysis = client.get(
        f"/api/assets/{asset['id']}/analysis", headers=api_headers
    ).json()
    assert analysis["analysis"]["status"] in {"simulated_skip", "completed"}
    assert analysis["artifacts"]


def test_publishers_status_and_review_flow(client, api_headers):

    status = client.get("/api/publishers/status", headers=api_headers)
    assert status.status_code == 200
    assert len(status.json()["platforms"]) == 3
    assert status.json()["mock_mode"] is True

    settings.assets_path.mkdir(parents=True, exist_ok=True)
    (settings.assets_path / "review_api.md").write_text(
        "- A visible parry reflected a projectile\n", encoding="utf-8"
    )
    scan = client.post("/api/assets/scan", headers=api_headers)
    assert scan.status_code == 200
    assets = client.get("/api/assets", headers=api_headers).json()["items"]
    asset = next(a for a in assets if a["filename"] == "review_api.md")
    processed = client.post(
        f"/api/assets/{asset['id']}/process?force=true", headers=api_headers
    )
    pack = processed.json()["pack"]
    assert pack["status"] == "pending_review"

    approved = client.post(
        f"/api/packs/{pack['id']}/approve", json={"note": "api bulk"}, headers=api_headers
    )
    assert approved.status_code == 200
    posts = client.get(f"/api/packs/{pack['id']}", headers=api_headers).json()["posts"]
    x_post = next(p for p in posts if p["platform"] == "x")
    assert x_post["latest_version"] == 1

    edited = client.post(
        f"/api/posts/{x_post['id']}/edit",
        json={"text": "Edited X copy for approval flow.", "note": "shorten"},
        headers=api_headers,
    )
    assert edited.status_code == 200
    assert edited.json()["version"] == 2

    queue = client.get("/api/review/queue?platform=x", headers=api_headers)
    assert queue.status_code == 200
    item = next(i for i in queue.json()["items"] if i["id"] == x_post["id"])
    assert item["status"] == "pending_approval"
    assert item["review_note"] == "shorten"

    reapproved = client.post(
        f"/api/posts/{x_post['id']}/approve",
        json={"note": "looks good"}, headers=api_headers,
    )
    assert reapproved.status_code == 200
    published = client.post(
        f"/api/posts/{x_post['id']}/publish-now", json={}, headers=api_headers
    )
    assert published.status_code == 200
    assert published.json()["ok"] is True
    task_id = published.json()["task_id"]
    assert task_id
    task = client.get(f"/api/publish/tasks/{task_id}", headers=api_headers)
    assert task.status_code == 200
    assert task.json()["status"] == "succeeded"
    assert task.json()["adapter"] == "mock"


def test_games_tracking_social_and_daily_report_api(client, api_headers):

    games = client.get("/api/games", headers=api_headers)
    assert games.status_code == 200
    assert games.json()["items"]
    game = games.json()["items"][0]
    assert game["steam_app_id"] == settings.steam_app_id

    tracking = client.get(
        "/api/tracking/url",
        params={"platform": "tiktok", "content_id": "pack9_tiktok", "game_id": game["game_id"]},
        headers=api_headers,
    )
    assert tracking.status_code == 200
    url = tracking.json()["url"]
    assert "utm_source=tiktok" in url
    assert "utm_content=pack9_tiktok" in url
    assert "utm_id=" in url

    csv_text = (
        "date,platform,campaign,content_id,impressions,clicks,spend\n"
        f"{utcnow().date()},tiktok,launch,pack1_tiktok,10000,300,12.5\n"
    )
    social = client.post(
        "/api/social/import",
        files={"file": ("social.csv", csv_text.encode("utf-8"), "text/csv")},
        headers=api_headers,
    )
    assert social.status_code == 200
    assert social.json()["imported"] == 1

    summary = client.get(
        f"/api/analytics/summary?days=28&game_id={game['game_id']}&platform=tiktok",
        headers=api_headers,
    )
    assert summary.status_code == 200
    assert summary.json()["totals"]["impressions"] == 10000
    assert summary.json()["totals"]["social_clicks"] == 300
    assert summary.json()["totals"]["visits"] == 0

    daily = client.post(
        f"/api/reports/daily?game_id={game['game_id']}", headers=api_headers
    )
    assert daily.status_code == 200
    assert daily.json()["ok"] is True
    assert (settings.reports_path / ("daily_" + daily.json()["day"] + ".md")).exists()

    insights = client.get(
        "/api/analytics/insights?days=28&use_ai=false", headers=api_headers
    )
    assert insights.status_code == 200
    assert insights.json()["insights"]["warnings"]


def test_steam_import_directory_api(client, api_headers):

    settings.steam_csv_path.mkdir(parents=True, exist_ok=True)
    (settings.steam_csv_path / "directory_test.csv").write_text(
        "date,utm_source,utm_medium,utm_campaign,utm_content,visits,wishlists,purchases,revenue\n"
        "2026-11-06,tiktok,social,launch,pack1_tiktok,70,4,0,0\n",
        encoding="utf-8",
    )
    result = client.post("/api/steam/import-directory", headers=api_headers)
    assert result.status_code == 200
    assert result.json()["files"] >= 1
