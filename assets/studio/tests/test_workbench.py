from __future__ import annotations

import json
import re

from app.config import settings
from app.models import Asset, ContentPack, Post
from app.services import operations
from app.services.publishers import get_publisher
from app.services.publishers.base import ValidationResult
from app.services.publishers.buffer import BufferPublisher


def test_editorial_import_preview_and_selected_mock_release(client, db, api_headers, monkeypatch):
    monkeypatch.setattr(settings, "mock_mode", True)
    monkeypatch.setattr(operations, "probe_media", lambda path: {
        "width": 1280 if path.stem == "landscape" else 1080,
        "height": 720 if path.stem == "landscape" else 1920,
        "duration": 10,
    })
    asset = Asset(filename="real.mp4", rel_path="real.mp4", sha256="a" * 64, kind="video", status="new")
    db.add(asset)
    db.flush()
    previous = ContentPack(asset_id=asset.id, title="Old cut", status="pending_review", dedupe_key="b" * 64)
    db.add(previous)
    db.flush()
    old_post = Post(pack_id=previous.id, platform="x", title="Old copy", status="pending_approval",
                    idempotency_key="historical:x")
    db.add(old_post)
    db.commit()
    manifest = {
        "replaces_pack_id": previous.id,
        "asset_id": asset.id, "title": "Vent route", "hook": "Take the vents.", "body": "Wishlist on Steam.",
        "summary_zh": "通风管道实机展示",
        "platforms": {
            "x": {"text": "Take the vents. Wishlist on Steam."},
            "youtube_shorts": {"title": "Vent route", "description": "Take the vents."},
            "tiktok": {"caption": "Take the vents."},
        },
    }
    files = {"horizontal": ("horizontal.mp4", b"wide"), "vertical": ("vertical.mp4", b"tall")}
    endpoint = "/api/operations/editorial"
    data = {"manifest": json.dumps(manifest)}
    assert client.post(endpoint, data=data, files=files).status_code == 401
    first = client.post(endpoint, headers=api_headers, data=data, files=files)
    assert first.status_code == 200, first.text
    pack_id = first.json()["pack"]["id"]
    assert first.json()["pack"]["status"] == "pending_review"
    assert client.post(endpoint, headers=api_headers, data=data, files=files).json()["pack"]["id"] == pack_id

    retired = [Post(pack_id=pack_id, platform=platform, title="Historical draft", status="pending_approval",
                    idempotency_key=f"historical:{platform}") for platform in ("discord", "reddit")]
    db.add_all(retired)
    db.commit()
    for post in retired:
        refused = client.post(f"/api/posts/{post.id}/publish-now", headers=api_headers, json={}).json()
        assert refused["ok"] is False and "已退出发布流程" in refused["reason"]

    client.post("/login", data={"username": settings.admin_username, "password": settings.admin_password})
    review_url = first.json()["review_url"]
    page = client.get(review_url).text
    assert "看片" in page and "横版成片" in page and "竖版成片" in page
    assert "同意并发布" in page and "只会记录模拟结果" in page
    assert "查看英文原稿" not in page and "批准" not in page and "拒绝" not in page
    redirected = client.get(f"/workbench/{previous.id}", follow_redirects=False)
    assert redirected.status_code == 303 and redirected.headers["location"] == review_url
    old_release = client.post(f"/api/posts/{old_post.id}/publish-now", headers=api_headers, json={}).json()
    assert old_release["ok"] is False and "新版本" in old_release["reason"]
    assert "Reddit" not in page and "Discord" not in page
    assert client.get(f"/media/videos/pack_{pack_id}/landscape.mp4").content == b"wide"
    posts = client.get(f"/api/packs/{pack_id}", headers=api_headers).json()["posts"]
    assert {post["platform"] for post in posts} == {"x", "youtube_shorts", "tiktok"}
    x = next(post for post in posts if post["platform"] == "x")
    assert all(post["status"] == "pending_approval" for post in posts)
    dispatch = f"/api/operations/packs/{pack_id}/release"
    ready = client.get(dispatch, headers=api_headers).json()
    assert ready["blocker"] == "" and all(row["mode"] == "mock" for row in ready["posts"])
    release = {"post_ids": [x["id"]], "revision": "a" * 64}
    assert client.post(dispatch, json=release).status_code == 401
    stale = client.post(dispatch, headers=api_headers, json=release)
    assert stale.status_code == 409 and "请刷新预览后再确认" in stale.json()["detail"]
    release["revision"] = ready["revision"]
    result = client.post(dispatch, headers=api_headers, json=release)
    assert result.json()["ok"]
    assert "模拟完成" in client.get(review_url).text
    result = client.post(dispatch, headers=api_headers, json=release)
    assert result.json()["ok"]
    assert len(list(settings.outbox_path.rglob("*.json"))) == 1
    after = client.get(f"/api/packs/{pack_id}", headers=api_headers).json()["posts"]
    assert all(post["status"] == "pending_approval" for post in after if post["platform"] != "x")

    assert client.post(f"{review_url}/release", data={"revision": ready["revision"]}).status_code == 403
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    submission = {"csrf_token": csrf, "revision": ready["revision"]}
    finished = client.post(f"{review_url}/release", data=submission)
    assert "已完成模拟发布" in finished.text and "同意并发布" not in finished.text
    client.post(f"{review_url}/release", data=submission)
    assert len(list(settings.outbox_path.rglob("*.json"))) == 3
    pack = client.get(f"/api/packs/{pack_id}", headers=api_headers).json()
    assert pack["status"] == "published"


def test_true_release_requires_current_media_policy_review(client, db, api_headers, monkeypatch):
    monkeypatch.setattr(settings, "mock_mode", False)
    monkeypatch.setattr(settings, "enable_real_publishing", True)
    monkeypatch.setattr(settings, "x_mode", "buffer")
    monkeypatch.setattr(settings, "tiktok_mode", "buffer")
    assert get_publisher("tiktok").publisher.mode == "export"
    monkeypatch.setattr(BufferPublisher, "validate", lambda *args: ValidationResult(ok=True))
    sent = []

    def send(_self, query, variables):
        sent.append(variables)
        return {"createPost": {"post": {"id": "test-post", "status": "buffer"}}}

    monkeypatch.setattr(BufferPublisher, "_graphql", send)
    media = settings.videos_path / "policy-test.mp4"
    media.write_bytes(b"checked media")
    asset = Asset(filename="capture.mp4", rel_path="capture.mp4", kind="video", sha256="e" * 64)
    pack = ContentPack(asset=asset, title="Preview", ai_provider="editorial", dedupe_key="f" * 64)
    post = Post(pack=pack, platform="x", title="Clip", variant_text="Ready to share.",
                video_path=str(media), status="pending_approval", idempotency_key="policy-test:x")
    db.add(post)
    db.commit()
    path = f"/api/operations/packs/{pack.id}"
    ready = client.get(f"{path}/release", headers=api_headers).json()
    release = {"post_ids": [post.id], "revision": ready["revision"]}
    assert client.post(f"{path}/release", headers=api_headers, json=release).status_code == 409
    assert not sent
    policy = {"post_id": post.id, "revision": ready["revision"], "notes": "Checked final media and rights."}
    assert client.post(f"{path}/policy-check", headers=api_headers, json=policy).status_code == 200
    media.write_bytes(b"changed media")
    assert client.post(f"{path}/release", headers=api_headers, json=release).status_code == 409
    assert not sent
    media.write_bytes(b"checked media")
    assert client.post(f"{path}/release", headers=api_headers, json=release).json()["ok"]
    assert len(sent) == 1
