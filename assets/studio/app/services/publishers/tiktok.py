from __future__ import annotations

import httpx

from app.config import settings
from app.models import ContentPack, Post
from app.services.publishers.base import (
    AuthStatus,
    Publisher,
    PublishResult,
    ValidationResult,
)
from app.services.video import resolve_media_path


class TikTokPublisher(Publisher):
    """Direct TikTok Content Posting API.

    The official API requires an audited developer app and a user access token.
    This adapter is intentionally conservative: without an audited app it refuses
    instead of using unofficial automation. Buffer is the preferred supported path.
    """

    name = "tiktok"
    mode = "live"
    supports_media = True
    supports_scheduling = False
    is_real = True
    official_docs = "https://developers.tiktok.com/doc/content-posting-api-get-started"

    def auth_status(self, probe: bool = False) -> AuthStatus:
        configured = bool(settings.tiktok_access_token)
        return AuthStatus(
            platform=self.platform,
            adapter=self.name,
            mode=self.mode,
            configured=configured,
            authorized=configured,
            detail=(
                "TikTok access token 已配置；直连发布还要求 Content Posting API 审核通过"
                if configured
                else "缺少 TIKTOK_ACCESS_TOKEN；建议使用 Buffer 官方接入"
            ),
            supports_auto_publish=False,
            supports_media=True,
            supports_scheduling=False,
            official_docs=self.official_docs,
        )

    def validate(self, post: Post, pack: ContentPack) -> ValidationResult:
        errors = []
        if not post.video_path or not resolve_media_path(post.video_path):
            errors.append("TikTok 需要视频文件")
        if len(post.variant_text) > 2200:
            errors.append("TikTok caption 超过 2200 字符")
        if not settings.tiktok_access_token:
            errors.append("TIKTOK_ACCESS_TOKEN 未配置")
        errors.append(
            "直连 TikTok 需要 Content Posting API 审核与合规的 file upload 流程；"
            "默认请使用 Buffer 或 export 模式"
        )
        return ValidationResult(ok=False, errors=errors)

    def create_task(
        self, post: Post, pack: ContentPack, task_id: str | None = None
    ) -> PublishResult:
        raise RuntimeError(
            "直连 TikTok 自动发布未启用：官方 Content Posting API 需要应用审核和文件上传流程。"
            "请使用 Buffer 官方接入（BUFFER_CHANNEL_TIKTOK）或 export 模式人工发布。"
        )

    def query_status(self, external_id: str) -> PublishResult:
        if not settings.tiktok_access_token:
            return PublishResult(
                ok=False, status="unknown", external_id=external_id,
                detail="TIKTOK_ACCESS_TOKEN 未配置",
            )
        try:
            with httpx.Client(timeout=30) as client:
                resp = client.post(
                    "https://open.tiktokapis.com/v2/post/publish/status/fetch/",
                    headers={"Authorization": f"Bearer {settings.tiktok_access_token}"},
                    json={"publish_id": external_id},
                )
                if resp.status_code >= 400:
                    return PublishResult(
                        ok=False, status="unknown", external_id=external_id,
                        detail=f"TikTok API HTTP {resp.status_code}",
                    )
                return PublishResult(
                    ok=True, status="unknown", external_id=external_id,
                    detail="TikTok 状态查询已返回", payload=resp.json(),
                )
        except httpx.HTTPError as exc:
            return PublishResult(
                ok=False, status="unknown", external_id=external_id,
                detail=f"TikTok 状态查询失败: {type(exc).__name__}",
            )
