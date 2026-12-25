from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

from app.config import settings
from app.models import ContentPack, Post
from app.services.publishers.base import (
    AuthStatus,
    Publisher,
    PublishResult,
    ValidationResult,
)
from app.services.video import resolve_media_path
from app.utils import utcnow


class ExportPublisher(Publisher):
    name = "export"
    mode = "export"
    supports_media = True
    supports_scheduling = False
    is_real = False

    def auth_status(self, probe: bool = False) -> AuthStatus:
        return AuthStatus(
            platform=self.platform,
            adapter=self.name,
            mode=self.mode,
            configured=True,
            authorized=True,
            detail="导出人工上传包，不调用平台 API",
            supports_auto_publish=False,
            supports_media=True,
            supports_scheduling=False,
        )

    def validate(self, post: Post, pack: ContentPack) -> ValidationResult:
        errors = []
        if not post.variant_text.strip():
            errors.append("文案为空")
        if post.platform in {"youtube_shorts", "tiktok"} and not post.video_path:
            errors.append(f"{post.platform} 需要视频文件")
        if post.video_path and not resolve_media_path(post.video_path).exists():
            errors.append("视频文件不存在")
        return ValidationResult(ok=not errors, errors=errors, warnings=["需要人工上传"])

    def create_task(
        self, post: Post, pack: ContentPack, task_id: str | None = None
    ) -> PublishResult:
        task_id = task_id or uuid.uuid4().hex
        folder = settings.drafts_path / f"pack_{pack.id}" / post.platform
        folder.mkdir(parents=True, exist_ok=True)
        meta = {
            "task_id": task_id,
            "platform": post.platform,
            "title": post.title,
            "text": post.variant_text,
            "tracking_url": post.tracking_url,
            "scheduled_at": post.scheduled_at.isoformat() if post.scheduled_at else None,
            "hashtags": pack.hashtags,
            "video_edit_notes": pack.video_edit_notes,
            "exported_at": utcnow().isoformat(),
        }
        if post.platform == "tiktok":
            meta["manual_publish_notes"] = "在 TikTok 开启商业内容披露，选择「自有品牌」，并核对原声和音乐的商业使用权。"
        (folder / "post.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (folder / "post.txt").write_text(post.variant_text, encoding="utf-8")
        source = resolve_media_path(post.video_path)
        if source and source.exists():
            target = folder / source.name
            if not target.exists():
                shutil.copy2(source, target)
        external_id = f"export-{post.platform}-{post.id}-{task_id[:8]}"
        return PublishResult(
            ok=True,
            status="exported",
            external_id=external_id,
            detail=f"已导出到 {folder}，请人工通过官方后台发布",
            payload=meta,
            task_id=task_id,
        )
