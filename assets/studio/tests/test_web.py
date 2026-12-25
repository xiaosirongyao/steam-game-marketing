from __future__ import annotations

import re

from app.config import settings


def _login(client):
    resp = client.post(
        "/login",
        data={"username": settings.admin_username, "password": settings.admin_password},
    )
    assert resp.status_code == 200
    assert "运营总览" in resp.text
    return resp


def test_login_and_pages_render(client):
    _login(client)
    pages = {
        "/": "运营总览",
        "/assets": "素材库",
        "/packs": "运营总览",
        "/posts": "发布任务",
        "/review": "运营总览",
        "/analytics": "营销分析",
        "/tracking": "UTM 追踪链接生成器",
        "/feedback": "社区反馈",
        "/settings": "集成状态",
    }
    for path, marker in pages.items():
        resp = client.get(path)
        assert resp.status_code == 200, path
        assert marker in resp.text, path
    settings_page = client.get("/settings")
    assert "AI 模型选择" in settings_page.text
    assert "当前视觉能力检查" in settings_page.text


def test_unauthenticated_redirects_to_login(client):
    resp = client.get("/packs")
    assert resp.status_code == 200
    assert "登录" in resp.text
    assert "审批队列" not in resp.text


def test_csrf_is_required_for_state_changes(client):
    page = _login(client)
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
    assert csrf

    blocked = client.post("/system/pause", data={"paused": "1", "reason": "x"})
    assert blocked.status_code == 403

    ok = client.post(
        "/system/pause",
        data={"paused": "1", "reason": "test", "csrf_token": csrf.group(1)},
    )
    assert ok.status_code == 200
    assert "系统已暂停" in ok.text
    client.post(
        "/system/pause",
        data={"paused": "0", "reason": "", "csrf_token": csrf.group(1)},
    )
