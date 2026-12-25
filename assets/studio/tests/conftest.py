from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

_isolation=tempfile.TemporaryDirectory(prefix="studio-tests-",ignore_cleanup_errors=True)
TEST_ROOT = Path(_isolation.name)

os.environ.update(
    {
        "ENV": "test", "MOCK_MODE": "true", "LANGUAGE":"zh", "DESKTOP_AUTH":"false", "SOCIAL_CSV_DIR":str(TEST_ROOT / "data" / "social_csv"),
        "DATABASE_URL": f"sqlite:///{(TEST_ROOT / 'test.db').as_posix()}",
        "DATA_DIR": str(TEST_ROOT / "data"),
        "ASSETS_DIR": str(TEST_ROOT / "data" / "assets"),
        "OUTPUTS_DIR": str(TEST_ROOT / "data" / "outputs"),
        "STEAM_CSV_DIR": str(TEST_ROOT / "data" / "steam_csv"),
        "STEAM_APP_ID":"123456",
        "GAME_NAME": "Test Game",
        "GAME_TAGLINE": "Bounce bullets and break the circuit.",
        "GAME_GENRE": "Action Roguelike",
        "GAME_STORE_URL": "https://store.steampowered.com/app/123456/Test_Game/",
        "GAME_BRIEF_FILE": str(TEST_ROOT / "data" / "game_brief.md"),
        "AI_PROVIDER": "mock",
        "AI_FALLBACK_TO_MOCK": "true",
        "VISION_PROVIDER": "mock",
        "VISION_MODEL": "mock-vision",
        "ALLOW_CONTENT_WITHOUT_VISION": "true",
        "ALLOW_SIMULATED_TEST_ASSETS": "true",
        "RUN_SCHEDULER": "false",
        "AUTO_SCAN_ENABLED": "false",
        "AUTO_BUILD_VIDEOS": "false",
        "AUTO_PUBLISH": "false",
        "ENABLE_REAL_PUBLISHING": "false",
        "EMERGENCY_PAUSE": "false",
        "BURN_SUBTITLES": "false",
        "MAX_SHORT_VIDEO_SECONDS": "4",
        "ADMIN_USERNAME": "admin",
        "ADMIN_PASSWORD": "test-password-123",
        "SECRET_KEY": "test-secret-key-that-is-long-enough-1234567890",
        "API_KEY": "test-api-key-1234567890",
        "ALLOW_INSECURE_DEMO_PASSWORDS": "false",
    }
)

import pytest  # noqa: E402

from app.config import settings  # noqa: E402
from app.db import Base, SessionLocal, engine, init_db  # noqa: E402
from app import models  # noqa: E402,F401


@pytest.fixture()
def db():
    if settings.data_path.exists():
        shutil.rmtree(settings.data_path, ignore_errors=True)
    settings.ensure_dirs()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    init_db()
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
        _ = db


@pytest.fixture()
def api_headers():
    return {"X-API-Key": settings.api_key}

def pytest_sessionfinish(session,exitstatus):
    engine.dispose()
    _isolation.cleanup()
