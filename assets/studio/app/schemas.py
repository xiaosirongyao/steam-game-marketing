from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class ApproveRequest(BaseModel):
    note: str = Field(default="", max_length=1000)
    actor: str | None = None


class RejectRequest(BaseModel):
    reason: str = Field(default="", max_length=2000)
    actor: str | None = None


class PauseRequest(BaseModel):
    paused: bool
    reason: str = Field(default="", max_length=500)
    actor: str | None = None


class FeedbackRequest(BaseModel):
    source: str = "discord"
    external_id: str = Field(default="", max_length=160)
    category: str = "other"
    message: str = Field(min_length=1, max_length=4000)
    author_id: str = Field(default="", max_length=200)
    status: str = "open"


class FeedbackStatusRequest(BaseModel):
    status: str = Field(pattern="^(open|triaged|closed)$")
    actor: str | None = None


class ReportRequest(BaseModel):
    week_start: date | None = None
    actor: str | None = None


class PublishNowRequest(BaseModel):
    actor: str | None = None


class AIConfigRequest(BaseModel):
    text_provider: str = "ollama"
    text_model: str = "qwen2.5vl:3b"
    vision_provider: str = "ollama"
    vision_model: str = "qwen2.5vl:3b"
    max_frames: int = Field(default=2, ge=1, le=4)


class EditorialX(BaseModel):
    text: str = Field(min_length=1, max_length=115)


class EditorialShorts(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=2000)


class EditorialTikTok(BaseModel):
    caption: str = Field(min_length=1, max_length=1200)


class EditorialPlatforms(BaseModel):
    x: EditorialX
    youtube_shorts: EditorialShorts
    tiktok: EditorialTikTok


class EditorialManifest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    asset_id: int = Field(gt=0)
    replaces_pack_id: int | None = Field(default=None, gt=0)
    title: str = Field(min_length=1, max_length=200)
    hook: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=2000)
    summary_zh: str = Field(min_length=1, max_length=500)
    notes_zh: str = Field(default="", max_length=1000)
    hashtags: list[str] = Field(default_factory=list, max_length=8)
    platforms: EditorialPlatforms


class EditorialReleaseRequest(BaseModel):
    revision: str = Field(min_length=64, max_length=64)
    post_ids: set[int] = Field(min_length=1, max_length=3)


class EditorialPolicyCheckRequest(BaseModel):
    revision: str = Field(min_length=64, max_length=64)
    post_id: int = Field(gt=0)
    notes: str = Field(min_length=1, max_length=800)


class PostEditRequest(BaseModel):
    title: str | None = None
    text: str | None = None
    scheduled_at: datetime | None = None
    note: str = ""
    actor: str | None = None


class DiscordReportRequest(BaseModel):
    source: str = "discord"
    external_id: str = Field(default="", max_length=160)
    kind: str = Field(default="other", max_length=40)
    summary: str = Field(default="", max_length=2000)
    author_id: str = Field(default="", max_length=200)
    severity: str = Field(default="normal", max_length=20)
    game_version: str = Field(default="", max_length=80)
    platform: str = Field(default="", max_length=80)
    steps: str = Field(default="", max_length=2500)
    expected: str = Field(default="", max_length=1200)
    actual: str = Field(default="", max_length=1200)
    extra: dict = Field(default_factory=dict)


class DiscordPauseRequest(BaseModel):
    paused: bool
    reason: str = Field(default="", max_length=500)
    actor: str | None = None


class DiscordSummaryRequest(BaseModel):
    day: date | None = None
