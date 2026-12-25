from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from app.config import settings
from app.models import Asset, AssetAnalysis
from app.services.ai_config import AIConfig
from app.services.vision import (
    VisionCapabilityError,
    analyze_asset,
    check_model_capability,
)


class _FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self) -> dict:
        return self._payload


class _FakeClient:
    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, url, json=None):
        return _FakeResponse(
            {
                "capabilities": ["completion", "vision"],
                "details": {"family": "fake-vl", "parameter_size": "1B"},
            }
        )


def test_openai_vision_allowlist():
    assert check_model_capability("openai", "gpt-4o-mini").vision is True
    assert check_model_capability("openai", "gpt-4.1").vision is True
    assert check_model_capability("openai", "text-only-model").vision is False
    assert check_model_capability("mock", "mock-vision").vision is False


def test_ollama_capability_uses_show(monkeypatch):
    import app.services.vision as vision_mod

    monkeypatch.setattr(vision_mod.httpx, "Client", _FakeClient)
    cap = check_model_capability("ollama", "fake-vision-model:testcap")
    assert cap.vision is True
    assert "vision" in cap.capabilities


def test_text_only_model_is_refused(db, monkeypatch):
    asset = Asset(
        filename="clip.mp4",
        rel_path="clip.mp4",
        sha256="a" * 64,
        kind="video",
        meta_json={},
    )
    db.add(asset)
    db.commit()
    monkeypatch.setattr(settings, "allow_content_without_vision", False)
    cfg = AIConfig("mock", "mock-v1", "mock", "mock-vision", 2)
    with pytest.raises(VisionCapabilityError) as exc:
        analyze_asset(db, asset, cfg, [{"index": 1, "timestamp": 0, "path": "missing.jpg"}])
    assert "没有真实图像理解能力" in str(exc.value)
    row = db.scalar(select(AssetAnalysis).where(AssetAnalysis.asset_id == asset.id))
    assert row is not None
    assert row.status == "failed"
    assert row.vision_capable is False


def test_mock_analysis_is_explicitly_simulated(db, monkeypatch):
    asset = Asset(
        filename="clip.mp4",
        rel_path="clip.mp4",
        sha256="b" * 64,
        kind="video",
        meta_json={"simulated": True},
    )
    db.add(asset)
    db.commit()
    monkeypatch.setattr(settings, "allow_content_without_vision", True)
    monkeypatch.setattr(settings, "allow_simulated_test_assets", True)
    cfg = AIConfig("mock", "mock-v1", "mock", "mock-vision", 2)
    result = analyze_asset(db, asset, cfg, [{"index": 1, "timestamp": 0, "path": "missing.jpg"}])
    assert result.simulated is True
    assert result.vision_capable is False
    assert "skipped" in result.summary.lower()
    row = db.scalar(select(AssetAnalysis).where(AssetAnalysis.asset_id == asset.id))
    assert row is not None and row.status == "simulated_skip"


def test_real_ollama_capability_if_available():
    """Live check is opt-in so CI/offline runs stay deterministic."""
    import os

    if os.getenv("RUN_OLLAMA_TESTS") != "1":
        pytest.skip("set RUN_OLLAMA_TESTS=1 to check local Ollama")
    cap = check_model_capability("ollama", settings.vision_model)
    assert cap.vision is True
    assert "vision" in cap.capabilities
