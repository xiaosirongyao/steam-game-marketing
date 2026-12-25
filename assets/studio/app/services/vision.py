from __future__ import annotations

import base64
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Asset, AssetAnalysis
from app.services.ai_config import AIConfig
from app.services.video import resolve_media_path
from app.utils import truncate, utcnow

log = logging.getLogger(__name__)

VISION_MODEL_HINTS = (
    "qwen2.5vl",
    "qwen2.5-vl",
    "qwen-vl",
    "qwen3-vl",
    "llava",
    "llama3.2-vision",
    "minicpm-v",
    "pixtral",
    "internvl",
    "glm-4v",
    "gpt-4o",
    "gpt-4.1",
    "gpt-5",
    "claude",
    "gemini",
)

_OPENAI_VISION_RE = re.compile(
    r"(gpt-4o|gpt-4\.1|gpt-5|claude|gemini|qwen.*vl|llava|pixtral|internvl|minicpm-v|glm-4v|vision)",
    re.I,
)
_CAPABILITY_CACHE: dict[str, "ModelCapability"] = {}


class VisionError(RuntimeError):
    pass


class VisionCapabilityError(VisionError):
    """Raised when the selected model cannot actually see images."""


@dataclass
class ModelCapability:
    provider: str
    model: str
    vision: bool
    capabilities: list[str] = field(default_factory=list)
    reason: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "provider": self.provider,
            "model": self.model,
            "vision": self.vision,
            "capabilities": self.capabilities,
            "reason": self.reason,
            "details": self.details,
        }


@dataclass
class VisionResult:
    provider: str
    model: str
    vision_capable: bool
    simulated: bool
    synthetic_asset: bool
    status: str
    summary: str
    visible_elements: list[str] = field(default_factory=list)
    ui_text: list[str] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)
    visual_style: list[str] = field(default_factory=list)
    highlight_candidates: list[dict[str, Any]] = field(default_factory=list)
    do_not_claim: list[str] = field(default_factory=list)
    wishlist_angle: str = ""
    frames: list[dict[str, Any]] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "provider": self.provider,
            "model": self.model,
            "vision_capable": self.vision_capable,
            "simulated": self.simulated,
            "synthetic_asset": self.synthetic_asset,
            "status": self.status,
            "summary": self.summary,
            "visible_elements": self.visible_elements,
            "ui_text": self.ui_text,
            "actions": self.actions,
            "visual_style": self.visual_style,
            "highlight_candidates": self.highlight_candidates,
            "do_not_claim": self.do_not_claim,
            "wishlist_angle": self.wishlist_angle,
            "frames": self.frames,
            "raw": self.raw,
        }

    def highlights(self) -> list[str]:
        values: list[str] = []
        for item in self.highlight_candidates:
            if isinstance(item, dict):
                text = item.get("reason") or item.get("description") or ""
            else:
                text = str(item)
            text = str(text).strip()
            if text and text not in values:
                values.append(text)
        if not values and self.summary:
            values = [self.summary[:160]]
        return values[:5]


def check_model_capability(
    provider: str,
    model: str,
    base_url: str | None = None,
) -> ModelCapability:
    provider = (provider or "").lower()
    model = (model or "").strip()
    if not model:
        return ModelCapability(provider, model, False, reason="模型名称为空")
    if provider == "ollama":
        url = (base_url or settings.ollama_base_url).rstrip("/")
        key = f"{url}|{model}"
        if key in _CAPABILITY_CACHE:
            return _CAPABILITY_CACHE[key]
        try:
            with httpx.Client(timeout=30) as client:
                resp = client.post(f"{url}/api/show", json={"model": model})
                if resp.status_code == 404:
                    raise VisionError(
                        f"Ollama 中不存在模型 {model}。先运行: ollama pull {model}"
                    )
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPError as exc:
            raise VisionError(
                f"无法连接 Ollama ({url}) 或查询模型能力: {type(exc).__name__}。"
                "请确认 Ollama 已运行且 app 容器可访问。"
            ) from exc
        capabilities = [str(c) for c in (data.get("capabilities") or [])]
        details = data.get("details") or {}
        capable = "vision" in capabilities
        reason = (
            "模型声明支持 vision"
            if capable
            else f"模型 capabilities={capabilities or ['completion']}，不支持图像输入"
        )
        result = ModelCapability(
            provider="ollama",
            model=model,
            vision=capable,
            capabilities=capabilities,
            reason=reason,
            details=details,
        )
        _CAPABILITY_CACHE[key] = result
        return result
    if provider == "openai":
        capable = bool(_OPENAI_VISION_RE.search(model))
        reason = (
            "模型名匹配已知视觉模型"
            if capable
            else "该名称不在已知视觉模型白名单内；请显式选择 gpt-4o / gpt-4.1 / claude / gemini 等视觉模型"
        )
        return ModelCapability(
            provider="openai",
            model=model,
            vision=capable,
            capabilities=["vision"] if capable else ["completion"],
            reason=reason,
        )
    if provider == "mock":
        return ModelCapability(
            provider="mock",
            model=model or "mock-vision",
            vision=False,
            capabilities=[],
            reason="mock 不具备视觉能力，只用于显式测试且会标记为模拟",
        )
    return ModelCapability(provider, model, False, reason=f"未知视觉提供方: {provider}")


def list_ollama_models(base_url: str | None = None) -> list[dict]:
    url = (base_url or settings.ollama_base_url).rstrip("/")
    try:
        with httpx.Client(timeout=15) as client:
            resp = client.get(f"{url}/api/tags")
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError:
        return []
    return [
        {
            "name": item.get("name"),
            "size": item.get("size"),
            "modified_at": item.get("modified_at"),
        }
        for item in data.get("models", [])
    ]


def _extract_json(text: str) -> dict:
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        raise VisionError("视觉模型未返回 JSON")
    try:
        return json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise VisionError(f"视觉模型 JSON 解析失败: {exc}") from exc


def _frame_prompt(asset: Asset, frame: dict, frame_count: int) -> str:
    return (
        f"You are analyzing frame {frame['index']} of {frame_count} extracted from "
        f"{asset.filename} ({asset.kind}, {asset.width}x{asset.height}, "
        f"{asset.duration or 'unknown'}s). This media may be a synthetic test clip. "
        "Describe ONLY what is visibly present. Do not invent gameplay mechanics, "
        "updates, features, names, numbers, or events that are not visible. If the "
        "image is a test pattern or otherwise not real gameplay, set "
        "is_synthetic_test=true and say so. Read visible UI text only if it is legible; "
        "otherwise leave ui_text empty. Return strict JSON with keys: "
        "is_synthetic_test (bool), description (string), visible_elements (string[]), "
        "ui_text (string[]), actions_observed (string[]), visual_style (string[]), "
        "highlight_candidates (string[]), wishlist_angle (string), "
        "do_not_claim (string[])."
    )


def _as_list(value: Any, limit: int = 20) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    result = []
    for item in value:
        text = str(item).strip()
        if text and text not in result:
            result.append(text[:300])
        if len(result) >= limit:
            break
    return result


def _call_ollama(asset: Asset, frames: list[dict], config: AIConfig) -> dict:
    url = settings.ollama_base_url.rstrip("/") + "/api/chat"
    per_frame: list[dict] = []
    combined = {
        "is_synthetic_test": False,
        "description": "",
        "visible_elements": [],
        "ui_text": [],
        "actions_observed": [],
        "visual_style": [],
        "highlight_candidates": [],
        "wishlist_angle": "",
        "do_not_claim": [],
        "frames": [],
    }
    for frame in frames:
        path = resolve_media_path(frame["path"])
        if not path or not path.exists():
            continue
        b64 = base64.b64encode(path.read_bytes()).decode("ascii")
        payload = {
            "model": config.vision_model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1, "num_predict": 700},
            "messages": [
                {
                    "role": "user",
                    "content": _frame_prompt(asset, frame, len(frames)),
                    "images": [b64],
                }
            ],
        }
        try:
            with httpx.Client(timeout=settings.vision_timeout_seconds) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                content = (resp.json().get("message") or {}).get("content", "")
        except httpx.HTTPError as exc:
            raise VisionError(
                f"Ollama 视觉调用失败: {type(exc).__name__}。"
                f"确认模型 {config.vision_model} 已拉取且服务可用。"
            ) from exc
        parsed = _extract_json(content)
        parsed["frame_index"] = frame["index"]
        parsed["frame_timestamp"] = frame["timestamp"]
        per_frame.append(parsed)
        combined["is_synthetic_test"] = combined["is_synthetic_test"] or bool(
            parsed.get("is_synthetic_test")
        )
        for key in (
            "visible_elements",
            "ui_text",
            "actions_observed",
            "visual_style",
            "highlight_candidates",
            "do_not_claim",
        ):
            combined[key] = _as_list(combined[key] + _as_list(parsed.get(key)))
        if parsed.get("description"):
            combined["description"] = (
                (combined["description"] + " " + str(parsed["description"]).strip()).strip()[:1200]
            )
        if parsed.get("wishlist_angle") and not combined["wishlist_angle"]:
            combined["wishlist_angle"] = str(parsed["wishlist_angle"])[:300]
    combined["frames"] = per_frame
    return combined


def _call_openai(asset: Asset, frames: list[dict], config: AIConfig) -> dict:
    if not settings.openai_api_key:
        raise VisionError("OPENAI_API_KEY 未配置，无法调用云端视觉模型")
    content: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": (
                f"Analyze these {len(frames)} frames from {asset.filename} ({asset.kind}). "
                "Describe ONLY visible facts. Do not invent gameplay, features, updates, "
                "numbers, or names. If frames are synthetic test patterns, mark "
                "is_synthetic_test=true. Return strict JSON with keys: is_synthetic_test, "
                "description, visible_elements, ui_text, actions_observed, visual_style, "
                "highlight_candidates, wishlist_angle, do_not_claim, frames (array with "
                "frame_index, description, visible_elements)."
            ),
        }
    ]
    for frame in frames:
        path = resolve_media_path(frame["path"])
        if not path or not path.exists():
            continue
        mime = "image/jpeg" if path.suffix.lower() in {".jpg", ".jpeg"} else "image/png"
        b64 = base64.b64encode(path.read_bytes()).decode("ascii")
        content.append({"type": "text", "text": f"Frame {frame['index']}:"})
        content.append(
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}
        )
    payload = {
        "model": config.vision_model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": content}],
    }
    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
    }
    try:
        with httpx.Client(timeout=settings.vision_timeout_seconds) as client:
            resp = client.post(
                settings.openai_base_url.rstrip("/") + "/chat/completions",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        raise VisionError(f"云端视觉调用失败: {type(exc).__name__}") from exc
    return _extract_json(data["choices"][0]["message"]["content"])


def _normalize(
    data: dict,
    frames: list[dict],
    asset: Asset,
    provider: str,
    model: str,
) -> VisionResult:
    synthetic = bool(data.get("is_synthetic_test")) or bool(
        (asset.meta_json or {}).get("simulated")
    )
    description = str(data.get("description") or "").strip()
    if not description:
        raise VisionError("视觉模型没有返回可见画面描述")
    highlights = _as_list(data.get("highlight_candidates"), limit=8)
    frame_details = data.get("frames") if isinstance(data.get("frames"), list) else []
    merged_frames = []
    for frame in frames:
        node = next(
            (
                item
                for item in frame_details
                if isinstance(item, dict) and int(item.get("frame_index", -1)) == frame["index"]
            ),
            {},
        )
        merged_frames.append({**frame, **(node if isinstance(node, dict) else {})})
    return VisionResult(
        provider=provider,
        model=model,
        vision_capable=True,
        simulated=synthetic,
        synthetic_asset=synthetic,
        status="completed",
        summary=truncate(description, 1600),
        visible_elements=_as_list(data.get("visible_elements")),
        ui_text=_as_list(data.get("ui_text")),
        actions=_as_list(data.get("actions_observed")),
        visual_style=_as_list(data.get("visual_style")),
        highlight_candidates=[
            {"reason": item, "source": "vision"}
            for item in highlights
        ],
        do_not_claim=_as_list(data.get("do_not_claim")),
        wishlist_angle=str(data.get("wishlist_angle") or "")[:300],
        frames=merged_frames,
        raw=data,
    )


def _mock_result(asset: Asset, config: AIConfig) -> VisionResult:
    synthetic = bool((asset.meta_json or {}).get("simulated"))
    return VisionResult(
        provider="mock",
        model=config.vision_model or "mock-vision",
        vision_capable=False,
        simulated=True,
        synthetic_asset=synthetic,
        status="simulated_skip",
        summary=(
            "VISION SKIPPED: no images were actually analyzed. This is a simulated "
            "test result and must not be treated as knowledge about the game."
        ),
        do_not_claim=[
            "Do not claim any gameplay, visuals, features, or updates from this asset.",
            "No visual model was used for this analysis.",
        ],
        frames=[],
        raw={"simulated": True, "note": "mock vision intentionally skipped real analysis"},
    )


def _save_analysis(db: Session, asset: Asset, result: VisionResult) -> AssetAnalysis:
    row = db.scalar(select(AssetAnalysis).where(AssetAnalysis.asset_id == asset.id))
    if row is None:
        row = AssetAnalysis(asset_id=asset.id)
        db.add(row)
    row.provider = result.provider
    row.model = result.model
    row.capability_checked = True
    row.vision_capable = result.vision_capable
    row.simulated = result.simulated
    row.synthetic_asset = result.synthetic_asset
    row.status = result.status
    row.summary = result.summary
    row.visible_elements = result.visible_elements
    row.ui_text = result.ui_text
    row.actions = result.actions
    row.visual_style = result.visual_style
    row.highlight_candidates = result.highlight_candidates
    row.do_not_claim = result.do_not_claim
    row.wishlist_angle = result.wishlist_angle
    row.frames = result.frames
    row.raw_json = result.raw
    row.error = None
    row.updated_at = utcnow()
    db.flush()
    return row


def _save_failure(
    db: Session, asset: Asset, config: AIConfig, error: str, capability: ModelCapability | None
) -> None:
    row = db.scalar(select(AssetAnalysis).where(AssetAnalysis.asset_id == asset.id))
    if row is None:
        row = AssetAnalysis(asset_id=asset.id)
        db.add(row)
    row.provider = config.vision_provider
    row.model = config.vision_model
    row.capability_checked = capability is not None
    row.vision_capable = bool(capability and capability.vision)
    row.simulated = False
    row.synthetic_asset = bool((asset.meta_json or {}).get("simulated"))
    row.status = "failed"
    row.error = error[:2000]
    row.summary = ""
    row.updated_at = utcnow()
    db.commit()


def analyze_asset(
    db: Session,
    asset: Asset,
    config: AIConfig,
    frames: list[dict] | None = None,
) -> VisionResult:
    frames = frames or []
    provider = config.vision_provider.lower()
    if asset.kind not in {"video", "image"}:
        raise VisionCapabilityError(
            "该素材不是图片或视频，无法进行视觉分析；请放入录屏或截图。"
        )
    if not frames:
        error = "没有提取到关键帧，无法进行视觉分析"
        _save_failure(db, asset, config, error, None)
        raise VisionCapabilityError(error)

    capability: ModelCapability | None = None
    try:
        if provider == "mock":
            if not settings.allow_content_without_vision:
                raise VisionCapabilityError(
                    "当前视觉模型为 mock，没有真实图像理解能力。请在管理界面选择 "
                    "Ollama 视觉模型（推荐 qwen2.5vl:3b）或支持视觉的云端模型，"
                    "或显式设置 ALLOW_CONTENT_WITHOUT_VISION=true 进行测试。"
                )
            result = _mock_result(asset, config)
        else:
            capability = check_model_capability(provider, config.vision_model)
            if not capability.vision:
                raise VisionCapabilityError(
                    f"模型 {config.vision_model} 不具备视觉能力：{capability.reason}。"
                    "请改用真正支持图像的模型（Ollama: qwen2.5vl:3b / llava / "
                    "llama3.2-vision；云端: gpt-4o / gpt-4.1 / claude / gemini）。"
                )
            if provider == "ollama":
                data = _call_ollama(asset, frames[: config.max_frames], config)
            elif provider == "openai":
                data = _call_openai(asset, frames[: config.max_frames], config)
            else:
                raise VisionCapabilityError(f"未知视觉提供方: {provider}")
            result = _normalize(data, frames[: config.max_frames], asset, provider, config.vision_model)
            if result.simulated and not settings.allow_simulated_test_assets:
                raise VisionCapabilityError(
                    "检测到模拟测试素材。请更换真实游戏录像，或显式允许模拟素材。"
                )
        _save_analysis(db, asset, result)
        db.commit()
        return result
    except VisionCapabilityError as exc:
        _save_failure(db, asset, config, str(exc), capability)
        raise
    except VisionError as exc:
        _save_failure(db, asset, config, str(exc), capability)
        raise
