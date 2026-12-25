from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import settings
from app.constants import PLATFORM_LIMITS
from app.models import Asset
from app.services.ai_config import AIConfig
from app.services.vision import VisionResult
from app.utils import truncate

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a senior marketing writer for an independent PC game studio.
Write factual, engaging English marketing copy. Never invent review scores, player counts,
awards, discounts, release dates, or features that are not in the supplied brief.
No engagement bait, no fake urgency, no astroturfing. Respect platform norms.
Return strict JSON only."""

SCHEMA_HINT = """{
  "title": "short campaign title",
  "hook": "one punchy English sentence",
  "body": "2-4 sentence factual description",
  "summary_zh": "简体中文，概括这条宣传内容的玩法卖点和 Steam 行动号召",
  "hashtags": ["#indiegame", "#gamedev"],
  "highlights": ["concrete gameplay highlight 1", "highlight 2", "highlight 3"],
  "video_edit_notes": "timestamp-free editing guidance for an editor",
  "compliance_notes": "disclosure / platform-rule reminders",
  "platforms": {
    "x": {"text": "<=280 chars, no link yet"},
    "youtube_shorts": {"title": "<=100 chars", "description": "description with CTA", "tags": ["tag"]},
    "tiktok": {"caption": "caption with CTA", "hashtags": ["#tag"]}
  }
}"""


class AIError(RuntimeError):
    pass


@dataclass
class AIResult:
    title: str
    hook: str
    body: str
    hashtags: list[str] = field(default_factory=list)
    highlights: list[str] = field(default_factory=list)
    video_edit_notes: str = ""
    compliance_notes: str = ""
    platforms: dict[str, Any] = field(default_factory=dict)
    provider: str = "mock"
    model: str = "mock-v1"

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "hook": self.hook,
            "body": self.body,
            "hashtags": self.hashtags,
            "highlights": self.highlights,
            "video_edit_notes": self.video_edit_notes,
            "compliance_notes": self.compliance_notes,
            "platforms": self.platforms,
            "provider": self.provider,
            "model": self.model,
        }


def _genre_tags() -> list[str]:
    base = ["#indiegame", "#gamedev", "#Steam"]
    words = re.findall(r"[A-Za-z]{4,}", settings.game_genre)
    for word in words[:2]:
        tag = "#" + word.lower()
        if tag not in base:
            base.append(tag)
    return base


def _is_mostly_english(text: str) -> bool:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    letters = len(re.findall(r"[A-Za-z]", text))
    return letters >= 8 and cjk == 0


def _brief_highlights(brief: str) -> list[str]:
    lines = []
    for raw in brief.splitlines():
        line = raw.strip()
        if not line.startswith(("- ", "* ")):
            continue
        candidate = line[2:].strip()
        if 12 <= len(candidate) <= 160 and _is_mostly_english(candidate):
            lines.append(candidate)
        if len(lines) >= 3:
            break
    if not lines:
        lines = [
            f"{settings.game_tagline}",
            f"A {settings.game_genre} built for {settings.game_target_audience}",
            "Short, replayable sessions with room to experiment",
        ]
    return lines[:3]


def _vision_facts(vision: Any | None) -> tuple[list[str], str, bool, bool]:
    """Return grounded facts, summary, simulated flag, and whether a real vision model ran."""
    if vision is None:
        return [], "", True, False
    capable = bool(getattr(vision, "vision_capable", False))
    simulated = bool(getattr(vision, "simulated", True)) or bool(
        getattr(vision, "synthetic_asset", False)
    )
    if not capable:
        return [], str(getattr(vision, "summary", "") or ""), True, False
    facts = list(getattr(vision, "highlights", lambda: [])())
    if not facts:
        facts = list(getattr(vision, "visible_elements", []) or [])
    summary = str(getattr(vision, "summary", "") or "")
    return facts[:4], summary, simulated, True


def _mock(
    asset: Asset,
    brief: str,
    vision: Any | None = None,
) -> AIResult:
    game = settings.game_name
    genre = settings.game_genre
    audience = settings.game_target_audience
    brief_highlights = _brief_highlights(brief)
    vision_facts, vision_summary, simulated, vision_used = _vision_facts(vision)
    facts = vision_facts or brief_highlights
    simulated = simulated or not vision_used
    tags = _genre_tags()
    media_label = {
        "video": "new gameplay clip",
        "image": "new screenshot",
        "text": "developer devlog",
    }.get(asset.kind, "new update")
    duration = f"{asset.duration:.0f}s " if asset.duration else ""
    prefix = "[SIMULATED TEST] " if simulated else ""
    title = truncate(f"{prefix}{game}: {facts[0]}", 120)
    hook = truncate(
        (
            f"{media_label.capitalize()} from {game} — {facts[0]}"
            if vision_used and not simulated
            else f"{prefix}{media_label.capitalize()} metadata for {game} (visual analysis skipped or simulated)."
        ),
        200,
    )
    body = (
        f"{game} is a {genre} for {audience}. "
        + (
            f"In the analyzed frames: {vision_summary or facts[0]} "
            if vision_used and not simulated
            else "This is a simulated test output; no visual claims about the game are made. "
        )
        + "Wishlist on Steam if that sounds like your kind of run."
    )
    x_text = truncate(
        f"{hook}\n\nWishlist {game} on Steam. {tags[0]} {tags[1]} {tags[2]}", 280
    )
    yt_desc = (
        f"{body}\n\nPlay the demo / wishlist on Steam: {settings.game_store_url}\n\n"
        + " ".join(tags)
    )
    platforms: dict[str, Any] = {
        "x": {"text": x_text},
        "youtube_shorts": {
            "title": truncate(f"{title} | {game}", 100),
            "description": yt_desc,
            "tags": [t.lstrip("#") for t in tags],
        },
        "tiktok": {
            "caption": truncate(f"{hook} Wishlist on Steam. {' '.join(tags[:3])}", 300),
            "hashtags": tags[:4],
        },
    }
    return AIResult(
        title=title,
        hook=hook,
        body=body,
        hashtags=tags,
        highlights=facts,
        video_edit_notes=(
            "Start on the strongest visible moment. Cut every pause longer than 0.4s. "
            "Keep one clear action per beat, add readable captions, end on the Steam wishlist CTA. "
            "Do not fabricate gameplay footage, UI, or reactions."
            + (
                " SIMULATED TEST: do not publish as real gameplay."
                if simulated
                else ""
            )
        ),
        compliance_notes=(
            (
                "SIMULATED / VISION-SKIPPED OUTPUT. No real visual analysis was used; "
                "do not publish as genuine gameplay. Replace with a real asset and a vision model."
            )
            if simulated
            else (
                "Generated from real extracted frames. Re-check visible facts, footage rights, "
                "store link and platform rules before publishing."
            )
        )
        + " Avoid repetitive posting.",
        platforms=platforms,
        provider="mock",
        model="mock-v1",
    )


def _extract_json(text: str) -> dict:
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        raise AIError("模型未返回 JSON 对象")
    return json.loads(cleaned[start : end + 1])


def _normalize(data: dict, provider: str, model: str) -> AIResult:
    platforms = data.get("platforms") if isinstance(data.get("platforms"), dict) else {}
    defaults = _mock(Asset(kind="text", filename="fallback"), "", None)

    def text(node: dict, key: str, fallback: str) -> str:
        value = node.get(key)
        return value.strip() if isinstance(value, str) and value.strip() else fallback

    x_node = platforms.get("x") or {}
    ys_node = platforms.get("youtube_shorts") or {}
    tt_node = platforms.get("tiktok") or {}

    normalized = {
        "x": {"text": truncate(text(x_node, "text", defaults.platforms["x"]["text"]), PLATFORM_LIMITS["x"])},
        "youtube_shorts": {
            "title": truncate(text(ys_node, "title", defaults.platforms["youtube_shorts"]["title"]), 100),
            "description": text(ys_node, "description", defaults.platforms["youtube_shorts"]["description"]),
            "tags": [str(t).lstrip("#") for t in (ys_node.get("tags") or defaults.platforms["youtube_shorts"]["tags"])][:15],
        },
        "tiktok": {
            "caption": truncate(
                text(tt_node, "caption", defaults.platforms["tiktok"]["caption"]),
                PLATFORM_LIMITS["tiktok"],
            ),
            "hashtags": [str(t) for t in (tt_node.get("hashtags") or defaults.platforms["tiktok"]["hashtags"])][:10],
        },
    }
    if summary_zh := text(data, "summary_zh", ""):
        normalized["_review"] = {"summary_zh": summary_zh[:500]}
    hashtags = [str(t) for t in (data.get("hashtags") or defaults.hashtags)][:10]
    highlights = [str(t) for t in (data.get("highlights") or defaults.highlights)][:6]
    return AIResult(
        title=truncate(text(data, "title", defaults.title), 300),
        hook=text(data, "hook", defaults.hook),
        body=text(data, "body", defaults.body),
        hashtags=hashtags,
        highlights=highlights,
        video_edit_notes=text(data, "video_edit_notes", defaults.video_edit_notes),
        compliance_notes=text(data, "compliance_notes", defaults.compliance_notes),
        platforms=normalized,
        provider=provider,
        model=model,
    )


def _vision_prompt_payload(vision: VisionResult | None) -> dict:
    if vision is None:
        return {"vision_used": False, "warning": "No visual analysis was performed."}
    return {
        "vision_used": vision.vision_capable and not vision.simulated,
        "simulated": vision.simulated,
        "synthetic_asset": vision.synthetic_asset,
        "provider": vision.provider,
        "model": vision.model,
        "summary": vision.summary,
        "visible_elements": vision.visible_elements,
        "ui_text": vision.ui_text,
        "actions_observed": vision.actions,
        "visual_style": vision.visual_style,
        "highlight_candidates": vision.highlights(),
        "do_not_claim": vision.do_not_claim,
        "wishlist_angle": vision.wishlist_angle,
    }


def _prompt(asset: Asset, brief: str, vision: VisionResult | None = None) -> str:
    meta = {
        "filename": asset.filename,
        "kind": asset.kind,
        "duration_seconds": asset.duration,
        "width": asset.width,
        "height": asset.height,
        "simulated_asset": bool((asset.meta_json or {}).get("simulated")),
    }
    vision_payload = _vision_prompt_payload(vision)
    return (
        f"Game brief:\n{brief}\n\n"
        f"Asset metadata:\n{json.dumps(meta, ensure_ascii=False)}\n\n"
        "REAL VISUAL ANALYSIS (extracted frames were analyzed by a vision model):\n"
        f"{json.dumps(vision_payload, ensure_ascii=False)}\n\n"
        "Use ONLY facts present in the visual analysis or game brief. Do not invent "
        "gameplay, features, updates, numbers, names, or events. If vision_used is false "
        "or simulated is true, prefix every platform title/hook with [SIMULATED TEST] and "
        "state that visual analysis was skipped; do not describe unseen gameplay. If the "
        "asset is synthetic, clearly label it as a test. Create platform-native variants "
        "for X, YouTube Shorts, and TikTok. Every version needs a clear Steam wishlist CTA. "
        "Write public copy in English and summary_zh in Simplified Chinese. The English body "
        "must name a concrete action and relevant object or location from the real visual analysis. "
        "Prefer an action over clothing, decorations or generic character descriptions. "
        f"Return JSON exactly in this shape:\n{SCHEMA_HINT}"
    )


def _call_ollama(prompt: str, model: str) -> dict:
    url = settings.ollama_base_url.rstrip("/") + "/api/chat"
    payload = {
        "model": model,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.4},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    }
    with httpx.Client(timeout=180) as client:
        resp = client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
    return _extract_json((data.get("message") or {}).get("content", ""))


def _call_openai(prompt: str, model: str) -> dict:
    if not settings.openai_api_key:
        raise AIError("OPENAI_API_KEY 未配置")
    url = settings.openai_base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "temperature": 0.4,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    }
    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
    }
    with httpx.Client(timeout=180) as client:
        resp = client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
    return _extract_json(data["choices"][0]["message"]["content"])


def _simulated_copy(asset: Asset, vision: VisionResult | None) -> AIResult:
    """Explicit test copy. Never claims real gameplay when vision was skipped/synthetic."""
    game = settings.game_name
    summary = truncate(getattr(vision, "summary", "") or "No visual model was used.", 500)
    title = f"[SIMULATED TEST] {game} — synthetic test asset (not gameplay)"
    hook = "SIMULATED TEST: generated test pattern, not real gameplay. No game features are claimed."
    body = (
        f"SIMULATED TEST output for {game}. {summary} "
        "This content exists only to verify the automation pipeline and must not be published."
    )
    tags = ["#test", "#workflowtest", "#notrealgameplay"]
    x_text = truncate(
        f"{hook}\n\nDo not publish. #test #notrealgameplay", 220
    )
    platforms = {
        "x": {"text": x_text},
        "youtube_shorts": {
            "title": "[SIMULATED TEST] Pipeline test — not gameplay",
            "description": f"{body}\n\nDo not publish.",
            "tags": ["test", "notrealgameplay"],
        },
        "tiktok": {
            "caption": "[SIMULATED TEST] Pipeline test only. Not real gameplay. Do not publish.",
            "hashtags": tags,
        },
    }
    return AIResult(
        title=title,
        hook=hook,
        body=body,
        hashtags=tags,
        highlights=["Simulated test pattern", "No real gameplay claims"],
        video_edit_notes="TEST ONLY. Do not publish. Replace with a real gameplay asset.",
        compliance_notes=(
            "SIMULATED TEST ASSET. No real gameplay was analyzed. All platform copy is a "
            "test fixture and must not be published. Replace with real footage and a vision model."
        ),
        platforms=platforms,
        provider="simulated-test",
        model=getattr(vision, "model", None) or "simulated",
    )


def _grounding_fallback(
    asset: Asset, brief: str, vision: VisionResult, result: AIResult
) -> AIResult:
    facts = vision.highlights() or vision.visible_elements
    stop = {
        "this", "that", "with", "from", "your", "game", "steam", "wishlist",
        "more", "into", "while", "their", "they", "have", "will", "about",
    }
    fact_words = {
        w for w in re.findall(r"[a-z]{4,}", " ".join([vision.summary, *facts]).lower())
        if w not in stop
    }
    out_words = set(re.findall(r"[a-z]{4,}", (result.title + " " + result.body).lower()))
    overlap = fact_words & out_words
    if settings.game_name.lower() not in (result.title + " " + result.body).lower():
        result.title = truncate(f"{settings.game_name}: {result.title}", 300)
    if fact_words and len(overlap) < 2:
        fallback = _mock(asset, brief, vision)
        fallback.provider = f"{result.provider}-grounding-fallback"
        fallback.model = result.model
        fallback.compliance_notes += (
            " [Text model output failed visual grounding check; deterministic copy from "
            "vision facts used instead.]"
        )
        return fallback
    return result


def generate_content(
    asset: Asset,
    brief: str | None = None,
    vision: VisionResult | None = None,
    config: AIConfig | None = None,
) -> AIResult:
    brief = brief if brief is not None else ""
    if config and config.text_provider == "local":
        name = settings.game_name
        intro = {"video":"A look at", "image":"A screenshot from", "text":"Development update for"}[asset.kind]
        title = f"{intro} {name}"
        tagline = settings.game_tagline.strip()
        hook = tagline if _is_mostly_english(tagline) else title
        body = f"{hook} Discover {name} on Steam."
        return AIResult(title=title, hook=hook, body=body, hashtags=["#indiegame", "#Steam"],
            compliance_notes="Local template, no visual or speech recognition. Review before use.",
            platforms={"x":{"text":body+" #indiegame"}, "youtube_shorts":{"title":title,"description":body},
                       "tiktok":{"caption":body+" #indiegame #Steam"}},
            provider="local", model="profile-template")
    if vision is None:
        # Never call a text model without visual grounding; it must not pretend to have seen media.
        result = _mock(asset, brief, None)
        result.provider = "no-vision-fallback"
        result.compliance_notes += (
            " [No visual analysis was available; no text model was called. "
            "Treat as test-only output.]"
        )
        return result
    if not vision.vision_capable or vision.simulated or vision.synthetic_asset:
        return _simulated_copy(asset, vision)
    provider = (config.text_provider if config else settings.ai_provider or "mock").lower()
    model = (
        config.text_model
        if config
        else (settings.ollama_model if provider == "ollama" else settings.openai_model)
    )
    if provider == "mock":
        return _mock(asset, brief, vision)
    try:
        prompt = _prompt(asset, brief, vision)
        if provider == "ollama":
            data = _call_ollama(prompt, model)
            result = _grounding_fallback(asset, brief, vision, _normalize(data, "ollama", model))
            if result.provider == "ollama-grounding-fallback":
                correction = (
                    "\nThe first draft had too little visible evidence. Write a new draft. "
                    "Keep at least two concrete words from the supplied visual summary or "
                    "highlight descriptions in the English body. Avoid reporting frame analysis "
                    "to the audience. Follow the JSON schema, including the Chinese summary."
                )
                try:
                    repaired = _normalize(_call_ollama(prompt + correction, model), "ollama", model)
                except (AIError, httpx.HTTPError, ValueError, TypeError, AttributeError):
                    return result
                return _grounding_fallback(asset, brief, vision, repaired)
            return result
        if provider == "openai":
            data = _call_openai(prompt, model)
            return _grounding_fallback(asset, brief, vision, _normalize(data, "openai", model))
        raise AIError(f"未知 AI_PROVIDER: {provider}")
    except Exception as exc:  # noqa: BLE001
        log.warning("AI 生成失败 (%s/%s): %s", provider, model, type(exc).__name__)
        if not settings.ai_fallback_to_mock:
            raise AIError(f"AI 生成失败: {exc}") from exc
        result = _mock(asset, brief, vision)
        result.provider = f"{provider}-fallback-to-mock"
        result.model = f"{model}-fallback"
        result.compliance_notes += f" [AI {provider} 调用失败，已回退到模拟内容；不得当作真实生成]"
        return result
