from __future__ import annotations

import json
import uuid

from app.config import settings
from app.models import ContentPack, Post
from app.services.publishers.base import (
    AuthStatus,
    Publisher,
    PublishResult,
    ValidationResult,
)
from app.utils import utcnow


class MockPublisher(Publisher):
    name = "mock"
    mode = "mock"
    supports_media = True
    supports_scheduling = True
    is_real = False
    official_docs = "local://mock"

    def auth_status(self, probe: bool = False) -> AuthStatus:
        return AuthStatus(
            platform=self.platform,
            adapter=self.name,
            mode=self.mode,
            configured=True,
            authorized=True,
            detail="MOCK_MODE / mock adapter：不会调用任何外部平台",
            supports_auto_publish=True,
            supports_media=True,
            supports_scheduling=True,
            official_docs=self.official_docs,
        )

    def validate(self, post: Post, pack: ContentPack) -> ValidationResult:
        errors = []
        if not post.variant_text.strip():
            errors.append("文案为空")
        if post.platform == "x" and len(post.variant_text) > 280:
            errors.append("X 文案超过 280 字符")
        return ValidationResult(
            ok=not errors,
            errors=errors,
            warnings=["当前为模拟发布，仅写入本地 outbox，不会发送到真实平台"],
        )

    def create_task(
        self, post: Post, pack: ContentPack, task_id: str | None = None
    ) -> PublishResult:
        task_id = task_id or uuid.uuid4().hex
        day = utcnow().strftime("%Y-%m-%d")
        folder = settings.outbox_path / day
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{post.platform}_post{post.id}_task{task_id[:12]}.json"
        external_id = f"mock-{post.platform}-{post.id}-{task_id[:8]}"
        payload = {
            "task_id": task_id,
            "external_id": external_id,
            "platform": post.platform,
            "title": post.title,
            "text": post.variant_text,
            "video_path": post.video_path,
            "tracking_url": post.tracking_url,
            "scheduled_at": post.scheduled_at.isoformat() if post.scheduled_at else None,
            "pack_id": pack.id,
            "post_id": post.id,
            "simulated_at": utcnow().isoformat(),
            "note": "SIMULATED PUBLISH — no external API was called.",
        }
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return PublishResult(
            ok=True,
            status="published",
            external_id=external_id,
            detail=f"模拟发布成功，写入 {path.name}",
            payload=payload,
            task_id=task_id,
        )

    def query_status(self, external_id: str) -> PublishResult:
        return PublishResult(
            ok=True,
            status="published",
            external_id=external_id,
            detail="模拟任务状态恒为 published",
        )
