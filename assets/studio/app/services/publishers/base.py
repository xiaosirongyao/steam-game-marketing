from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from app.models import ContentPack, Post


@dataclass
class AuthStatus:
    platform: str
    adapter: str
    mode: str
    configured: bool
    authorized: bool
    detail: str = ""
    account: str = ""
    supports_auto_publish: bool = False
    supports_media: bool = False
    supports_scheduling: bool = False
    official_docs: str = ""

    def to_dict(self) -> dict:
        return {
            "platform": self.platform,
            "adapter": self.adapter,
            "mode": self.mode,
            "configured": self.configured,
            "authorized": self.authorized,
            "detail": self.detail,
            "account": self.account,
            "supports_auto_publish": self.supports_auto_publish,
            "supports_media": self.supports_media,
            "supports_scheduling": self.supports_scheduling,
            "official_docs": self.official_docs,
        }


@dataclass
class ValidationResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"ok": self.ok, "errors": self.errors, "warnings": self.warnings}


@dataclass
class PublishResult:
    ok: bool
    status: str
    external_id: str | None = None
    detail: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    task_id: str | None = None


class Publisher:
    platform = "base"
    name = "base"
    mode = "mock"
    supports_media = False
    supports_scheduling = False
    is_real = False
    official_docs = ""

    def __init__(self, platform: str | None = None):
        if platform:
            self.platform = platform

    def auth_status(self, probe: bool = False) -> AuthStatus:
        raise NotImplementedError

    def validate(self, post: Post, pack: ContentPack) -> ValidationResult:
        raise NotImplementedError

    def create_task(
        self, post: Post, pack: ContentPack, task_id: str | None = None
    ) -> PublishResult:
        raise NotImplementedError

    def query_status(self, external_id: str) -> PublishResult:
        return PublishResult(
            ok=True,
            status="unknown",
            detail="该适配器不支持远程状态查询",
        )

    def publish(self, post: Post, pack: ContentPack) -> PublishResult:
        return self.create_task(post, pack, task_id=uuid.uuid4().hex)

    def health(self) -> dict[str, Any]:
        auth = self.auth_status()
        return {
            "name": self.name,
            "platform": self.platform,
            "mode": self.mode,
            "real": self.is_real,
            "supports_media": self.supports_media,
            "supports_scheduling": self.supports_scheduling,
            "auth": auth.to_dict(),
        }
