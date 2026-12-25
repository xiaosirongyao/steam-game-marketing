from __future__ import annotations

import re

from app.config import settings
from app.services.ingest import scan_assets


def test_web_upload_without_generation(client):
    login = client.post(
        "/login",
        data={"username": settings.admin_username, "password": settings.admin_password},
    )
    assert login.status_code == 200
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', login.text)
    assert csrf
    resp = client.post(
        "/assets/upload",
        data={"csrf_token": csrf.group(1), "auto_generate": "0"},
        files={
            "files": (
                "browser_upload_test.md",
                b"# browser upload\n- a visible fact\n",
                "text/markdown",
            )
        },
    )
    assert resp.status_code == 200
    assert "browser_upload_test.md" in resp.text
    assert (settings.assets_path / "browser_upload_test.md").exists()
    assert "已上传" in resp.text
