from __future__ import annotations

from app.models import Asset
from app.services.ai import generate_content
from app.services.vision import VisionResult


def test_mock_ai_generates_english_platform_variants():
    asset = Asset(
        filename="gameplay.mp4",
        rel_path="gameplay.mp4",
        sha256="a" * 64,
        kind="video",
        duration=8.0,
        width=1280,
        height=720,
        meta_json={},
    )
    brief = "- Perfect parries reflect bullets back at enemies\n- Chain combos for score multipliers\n"
    vision = VisionResult(
        provider="ollama",
        model="qwen2.5vl:3b",
        vision_capable=True,
        simulated=False,
        synthetic_asset=False,
        status="completed",
        summary="A blue character reflects a projectile on a neon platform.",
        visible_elements=["blue character", "neon platform", "projectile"],
        highlight_candidates=[{"reason": "Projectile reflected by the blue character"}],
        do_not_claim=["Do not claim unseen enemies."],
    )
    result = generate_content(asset, brief, vision=vision)
    assert result.provider == "mock"
    assert "Projectile reflected" in " ".join(result.highlights) or "blue character" in result.body
    assert result.platforms.keys() == {"x", "youtube_shorts", "tiktok"}
    assert "Test Game" in result.title
    assert all(ord(ch) < 128 for ch in result.title), "mock 文案标题应为英文"
    assert len(result.platforms["x"]["text"]) <= 280


def test_no_vision_never_calls_text_model():
    asset = Asset(
        filename="gameplay.mp4", rel_path="gameplay.mp4", sha256="e" * 64,
        kind="video", duration=8.0, width=1280, height=720, meta_json={},
    )
    result = generate_content(asset, "- Some text brief", vision=None)
    assert result.provider == "no-vision-fallback"
    assert "[SIMULATED TEST]" in result.title
    assert "no text model was called" in result.compliance_notes


def test_unrelated_text_model_output_falls_back_to_vision_facts():
    from app.services.ai import AIResult, _grounding_fallback

    asset = Asset(
        filename="gameplay.mp4", rel_path="gameplay.mp4", sha256="f" * 64,
        kind="video", duration=8.0, width=1280, height=720, meta_json={},
    )
    vision = VisionResult(
        provider="ollama", model="qwen2.5vl:3b", vision_capable=True,
        simulated=False, synthetic_asset=False, status="completed",
        summary="A blue character reflects a projectile on a neon platform.",
        visible_elements=["blue character", "neon platform"],
        highlight_candidates=[{"reason": "Blue character reflects a projectile"}],
    )
    bad = AIResult(
        title="The Unseen: A Stealth Adventure",
        hook="A completely unrelated stealth game.",
        body="Mature stealth content with no relation to the frames.",
        platforms={"x": {"text": "unrelated"}},
        provider="ollama", model="qwen2.5vl:3b",
    )
    fixed = _grounding_fallback(asset, "", vision, bad)
    assert "grounding-fallback" in fixed.provider
    assert "Test Game" in fixed.title


def test_local_model_retries_an_ungrounded_draft(monkeypatch):
    from app.services import ai
    from app.services.ai_config import AIConfig

    asset = Asset(filename="gameplay.mp4", kind="video", meta_json={})
    vision = VisionResult(
        provider="ollama", model="local", vision_capable=True, simulated=False,
        synthetic_asset=False, status="completed",
        summary="A character crosses a platform and reflects a projectile.",
    )
    prompts = []

    def answer(prompt, model):
        prompts.append(prompt)
        if len(prompts) == 1:
            return {"title": "A new adventure", "body": "Wishlist Test Game on Steam."}
        return {"title": "Reflect the projectile", "body": "Reflect a projectile from the platform in Test Game.",
                "summary_zh": "展示角色在平台上反弹飞行物。"}

    monkeypatch.setattr(ai, "_call_ollama", answer)
    result = generate_content(asset, vision=vision, config=AIConfig("ollama", "local", "ollama", "local", 2))
    assert len(prompts) == 2 and "too little visible evidence" in prompts[1]
    assert result.provider == "ollama"
    assert result.platforms["_review"]["summary_zh"] == "展示角色在平台上反弹飞行物。"
