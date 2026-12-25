from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.config import settings
from app.services.state import get_state, set_state


@dataclass
class AIConfig:
    text_provider: str
    text_model: str
    vision_provider: str
    vision_model: str
    max_frames: int

    def to_dict(self) -> dict:
        return {
            "text_provider": self.text_provider,
            "text_model": self.text_model,
            "vision_provider": self.vision_provider,
            "vision_model": self.vision_model,
            "max_frames": self.max_frames,
        }


def _default_text_model(provider: str) -> str:
    if provider == "ollama":
        return settings.ollama_model
    if provider == "openai":
        return settings.openai_model
    return "mock-v1"


def get_ai_config(db: Session) -> AIConfig:
    text_provider = get_state(db, "ai_text_provider", settings.ai_provider) or "mock"
    text_model = get_state(db, "ai_text_model", _default_text_model(text_provider))
    vision_provider = get_state(db, "ai_vision_provider", settings.vision_provider) or "ollama"
    vision_model = get_state(db, "ai_vision_model", settings.vision_model) or settings.vision_model
    max_frames = get_state(db, "ai_vision_max_frames", str(settings.vision_max_frames))
    try:
        max_frames_int = max(1, min(int(max_frames), 4))
    except ValueError:
        max_frames_int = settings.vision_max_frames
    return AIConfig(
        text_provider=text_provider,
        text_model=text_model,
        vision_provider=vision_provider,
        vision_model=vision_model,
        max_frames=max_frames_int,
    )


def save_ai_config(
    db: Session,
    *,
    text_provider: str,
    text_model: str,
    vision_provider: str,
    vision_model: str,
    max_frames: int,
) -> AIConfig:
    text_provider = (text_provider or "mock").lower()
    vision_provider = (vision_provider or "ollama").lower()
    if text_provider not in {"mock", "ollama", "openai", "local"}:
        raise ValueError("文本模型提供方必须是 mock / ollama / openai")
    if vision_provider not in {"mock", "ollama", "openai", "local"}:
        raise ValueError("视觉模型提供方必须是 mock / ollama / openai")
    if not text_model.strip() or not vision_model.strip():
        raise ValueError("模型名称不能为空")
    set_state(db, "ai_text_provider", text_provider)
    set_state(db, "ai_text_model", text_model.strip()[:160])
    set_state(db, "ai_vision_provider", vision_provider)
    set_state(db, "ai_vision_model", vision_model.strip()[:160])
    set_state(db, "ai_vision_max_frames", str(max(1, min(int(max_frames), 4))))
    db.commit()
    return get_ai_config(db)
