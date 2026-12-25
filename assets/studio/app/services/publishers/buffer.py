from __future__ import annotations

import logging
import uuid
from urllib.parse import urlsplit

import httpx

from app.config import settings
from app.models import ContentPack, Post
from app.services.media import probe_media
from app.services.video import resolve_media_path
from app.services.publishers.base import (
    AuthStatus,
    Publisher,
    PublishResult,
    ValidationResult,
)

log = logging.getLogger(__name__)

BUFFER_ENDPOINT = "https://api.buffer.com"
CHANNEL_FIELDS = {
    "x": "buffer_channel_x",
    "youtube_shorts": "buffer_channel_youtube",
    "tiktok": "buffer_channel_tiktok",
}


def channel_id(platform: str) -> str:
    return getattr(settings, CHANNEL_FIELDS.get(platform, ""), "") or ""


def public_media_url(post: Post) -> str | None:
    base = (settings.public_media_base_url or "").rstrip("/")
    if not base or not post.video_path:
        return None
    relative = post.video_path.replace("\\", "/")
    for prefix in ("data/outputs/", "./data/outputs/"):
        if relative.startswith(prefix):
            relative = relative[len(prefix):]
            break
    return f"{base}/{relative.lstrip('/')}"


class BufferPublisher(Publisher):
    """Official Buffer GraphQL API (verified 2026-11).

    Buffer adapter for X, YouTube Shorts and TikTok.
    Media must be hosted at a stable, public HTTPS URL (Buffer has no upload endpoint).
    """

    name = "buffer"
    mode = "buffer"
    supports_media = True
    supports_scheduling = True
    is_real = True
    official_docs = "https://developers.buffer.com/"

    def __init__(self, platform: str | None = None):
        super().__init__(platform)
        self.channel_id = channel_id(self.platform)

    def auth_status(self, probe: bool = False) -> AuthStatus:
        configured = bool(settings.buffer_api_key and self.channel_id)
        account = ""
        detail = (
            f"Buffer API Key + channel configured for {self.platform}"
            if configured
            else "缺少 BUFFER_API_KEY 或该平台的 BUFFER_CHANNEL_* ID"
        )
        authorized = configured
        if probe and settings.buffer_api_key:
            try:
                data = self._graphql("query { account { id email } }")
                account = str((data.get("account") or {}).get("email") or "")
                authorized = True
                detail = "Buffer API Key 验证成功"
            except Exception as exc:  # noqa: BLE001
                authorized = False
                detail = f"Buffer 授权验证失败: {type(exc).__name__}"
        return AuthStatus(
            platform=self.platform,
            adapter=self.name,
            mode=self.mode,
            configured=configured,
            authorized=authorized,
            detail=detail,
            account=account,
            supports_auto_publish=True,
            supports_media=True,
            supports_scheduling=True,
            official_docs=self.official_docs,
        )

    def validate(self, post: Post, pack: ContentPack) -> ValidationResult:
        errors: list[str] = []
        warnings: list[str] = []
        if not settings.buffer_api_key:
            errors.append("BUFFER_API_KEY 未配置")
        if not self.channel_id:
            errors.append(f"未配置 {self.platform} 的 Buffer channel ID")
        if not post.variant_text.strip():
            errors.append("文案为空")
        if self.platform == "x" and len(post.variant_text) > 280:
            errors.append("X 文案超过 280 字符")
        if self.platform == "tiktok":
            errors.append("请导出后在 TikTok 打开自有品牌推广标记。")
        if self.platform == "youtube_shorts":
            if not post.video_path:
                errors.append("YouTube Shorts 需要视频")
            if not post.title.strip() or len(post.title) > 100:
                errors.append("YouTube Shorts 标题需为 1–100 字符。")
        if post.video_path:
            url = public_media_url(post)
            try:
                parsed = urlsplit(url or "")
                valid_url = parsed.scheme == "https" and bool(parsed.hostname)
            except ValueError:
                valid_url = False
            if not valid_url:
                errors.append(
                    "Buffer 不接受本地上传；请配置 PUBLIC_MEDIA_BASE_URL，"
                    "并把视频同步到该公网路径，或改用 export 模式"
                )
            path = resolve_media_path(post.video_path)
            info = probe_media(path) if path and path.is_file() else {}
            duration, width, height = (info.get(key) for key in ("duration", "width", "height"))
            if not (duration and width and height):
                errors.append("无法读取待发布视频的时长或画幅。")
            elif self.platform == "youtube_shorts" and (width >= height or duration > 180):
                errors.append("通过 Buffer 发布的 YouTube Shorts 需要竖版，时长不超过 3 分钟。")
        warnings.append("Buffer API 创建的是排期/发布请求，最终状态以 Buffer 返回为准")
        return ValidationResult(ok=not errors, errors=errors, warnings=warnings)

    def _graphql(self, query: str, variables: dict | None = None) -> dict:
        if not settings.buffer_api_key:
            raise RuntimeError("BUFFER_API_KEY 未配置")
        payload = {"query": query}
        if variables:
            payload["variables"] = variables
        with httpx.Client(timeout=60) as client:
            resp = client.post(
                BUFFER_ENDPOINT,
                headers={
                    "Authorization": f"Bearer {settings.buffer_api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            if resp.status_code >= 400:
                raise RuntimeError(f"Buffer HTTP {resp.status_code}: {resp.text[:300]}")
            data = resp.json()
        if data.get("errors"):
            raise RuntimeError(f"Buffer GraphQL 错误: {str(data['errors'])[:400]}")
        return data.get("data") or {}

    def create_task(
        self, post: Post, pack: ContentPack, task_id: str | None = None
    ) -> PublishResult:
        if not settings.enable_real_publishing:
            raise RuntimeError("真实发布被禁用：ENABLE_REAL_PUBLISHING=false")
        validation = self.validate(post, pack)
        if not validation.ok:
            raise RuntimeError("; ".join(validation.errors))
        task_id = task_id or uuid.uuid4().hex
        input_data: dict = {
            "text": post.variant_text,
            "channelId": self.channel_id,
            "schedulingType": "automatic",
            "mode": "customScheduled",
            "dueAt": (
                post.scheduled_at.isoformat() + "Z"
                if post.scheduled_at and not post.scheduled_at.tzinfo
                else (post.scheduled_at.isoformat() if post.scheduled_at else None)
            ),
        }
        if not input_data["dueAt"]:
            input_data["mode"] = "addToQueue"
            input_data.pop("dueAt", None)
        media_url = public_media_url(post)
        if media_url:
            input_data["assets"] = [{"video": {"url": media_url}}]
        if self.platform == "youtube_shorts":
            input_data["metadata"] = {"youtube": {"title": post.title, "type": "short", "categoryId": "20"}}
        mutation = """
        mutation CreatePost($input: CreatePostInput!) {
          createPost(input: $input) {
            ... on PostActionSuccess { post { id text dueAt status } }
            ... on MutationError { message }
          }
        }
        """
        data = self._graphql(mutation, {"input": input_data})
        node = data.get("createPost") or {}
        if node.get("message"):
            raise RuntimeError(f"Buffer 创建失败: {node['message']}")
        post_node = node.get("post") or {}
        external_id = str(post_node.get("id") or "")
        if not external_id:
            raise RuntimeError("Buffer 未返回 post id")
        return PublishResult(
            ok=True,
            status="published",
            external_id=external_id,
            detail=f"Buffer 已接收排期/发布（status={post_node.get('status', 'scheduled')}）",
            payload={"task_id": task_id, "input": input_data, "post": post_node},
            task_id=task_id,
        )

    def query_status(self, external_id: str) -> PublishResult:
        if not settings.buffer_organization_id:
            return PublishResult(
                ok=False,
                status="unknown",
                external_id=external_id,
                detail="需要 BUFFER_ORGANIZATION_ID 才能查询 Buffer 状态",
            )
        query = """
        query Post($input: PostInput!) {
          post(input: $input) { id status dueAt }
        }
        """
        data = self._graphql(
            query,
            {"input": {"organizationId": settings.buffer_organization_id, "id": external_id}},
        )
        node = data.get("post") or {}
        return PublishResult(
            ok=True,
            status=str(node.get("status") or "unknown"),
            external_id=external_id,
            detail=f"Buffer 状态: {node.get('status')}",
            payload=node,
        )
