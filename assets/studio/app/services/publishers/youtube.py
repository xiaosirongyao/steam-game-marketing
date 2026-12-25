from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import httpx

from app.config import settings
from app.models import ContentPack, Post
from app.services.media import probe_media
from app.services.publishers.base import (
    AuthStatus,
    Publisher,
    PublishResult,
    ValidationResult,
)
from app.services.video import resolve_media_path


class YouTubePublisher(Publisher):
    name = "youtube"
    mode = "live"
    supports_media = True
    supports_scheduling = True
    is_real = True
    official_docs = "https://developers.google.com/youtube/v3/guides/uploading_a_video"

    def _configured(self) -> bool:
        return bool(
            settings.youtube_client_id
            and settings.youtube_client_secret
            and settings.youtube_refresh_token
        )

    def _access_token(self) -> str:
        if not self._configured():
            raise RuntimeError("YouTube OAuth 凭证未配置")
        with httpx.Client(timeout=45) as client:
            resp = client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": settings.youtube_client_id,
                    "client_secret": settings.youtube_client_secret,
                    "refresh_token": settings.youtube_refresh_token,
                    "grant_type": "refresh_token",
                },
            )
            if resp.status_code >= 400:
                raise RuntimeError(f"YouTube token 刷新失败: HTTP {resp.status_code}")
            return str(resp.json().get("access_token") or "")

    def auth_status(self, probe: bool = False) -> AuthStatus:
        configured = self._configured()
        authorized = configured
        detail = "YouTube OAuth 已配置" if configured else "缺少 YouTube client/refresh token"
        if probe and configured:
            try:
                if self._access_token():
                    authorized = True
                    detail = "YouTube access token 刷新成功"
            except Exception as exc:  # noqa: BLE001
                authorized = False
                detail = f"YouTube 授权失败: {type(exc).__name__}"
        return AuthStatus(
            platform=self.platform,
            adapter=self.name,
            mode=self.mode,
            configured=configured,
            authorized=authorized,
            detail=detail,
            supports_auto_publish=True,
            supports_media=True,
            supports_scheduling=True,
            official_docs=self.official_docs,
        )

    def validate(self, post: Post, pack: ContentPack) -> ValidationResult:
        errors = []
        warnings = []
        path = resolve_media_path(post.video_path)
        if not path or not path.exists():
            errors.append("YouTube 上传需要存在的视频文件")
        else:
            info = probe_media(path)
            if post.platform == "youtube_shorts":
                if (info.get("width") or 0) >= (info.get("height") or 0):
                    warnings.append("Shorts 建议使用 9:16 竖版；当前可能不是竖版")
                if (info.get("duration") or 0) > 180:
                    errors.append("YouTube Shorts 时长建议 <=180 秒")
        if len(post.title) > 100:
            errors.append("YouTube 标题超过 100 字符")
        if not self._configured():
            errors.append("YouTube OAuth 凭证未配置")
        if settings.youtube_privacy not in {"private", "unlisted", "public"}:
            errors.append("YOUTUBE_PRIVACY 必须是 private/unlisted/public")
        return ValidationResult(ok=not errors, errors=errors, warnings=warnings)

    def create_task(
        self, post: Post, pack: ContentPack, task_id: str | None = None
    ) -> PublishResult:
        if not settings.enable_real_publishing:
            raise RuntimeError("YouTube 真实发布被禁用：ENABLE_REAL_PUBLISHING=false")
        validation = self.validate(post, pack)
        if not validation.ok:
            raise RuntimeError("; ".join(validation.errors))
        task_id = task_id or uuid.uuid4().hex
        path = resolve_media_path(post.video_path)
        assert path is not None and path.exists()
        token = self._access_token()
        status: dict = {"privacyStatus": settings.youtube_privacy}
        if settings.youtube_privacy == "private" and post.scheduled_at:
            if post.scheduled_at > datetime.utcnow() + timedelta(minutes=5):
                status["publishAt"] = post.scheduled_at.isoformat() + "Z"
        metadata = {
            "snippet": {
                "title": post.title[:100] or settings.game_name,
                "description": post.variant_text[:5000],
                "tags": pack.hashtags[:15],
                "categoryId": "20",
            },
            "status": status,
        }
        headers = {"Authorization": f"Bearer {token}"}
        with httpx.Client(timeout=120) as client:
            init = client.post(
                "https://www.googleapis.com/upload/youtube/v3/videos",
                params={"uploadType": "resumable", "part": "snippet,status"},
                headers={
                    **headers,
                    "Content-Type": "application/json; charset=UTF-8",
                    "X-Upload-Content-Type": "video/mp4",
                    "X-Upload-Content-Length": str(path.stat().st_size),
                },
                json=metadata,
            )
            if init.status_code >= 400:
                raise RuntimeError(f"YouTube 初始化上传失败: HTTP {init.status_code}")
            location = init.headers.get("Location")
            if not location:
                raise RuntimeError("YouTube 未返回 resumable upload URL")
            with path.open("rb") as fh:
                upload = client.put(
                    location,
                    headers={**headers, "Content-Type": "video/mp4"},
                    content=fh,
                    timeout=600,
                )
            if upload.status_code >= 400:
                raise RuntimeError(f"YouTube 上传失败: HTTP {upload.status_code}")
            video = upload.json()
        video_id = str(video.get("id") or "")
        if not video_id:
            raise RuntimeError("YouTube 未返回视频 ID")
        return PublishResult(
            ok=True,
            status="published",
            external_id=video_id,
            detail=f"YouTube 上传成功（privacy={settings.youtube_privacy}）",
            payload={"task_id": task_id, "video": video},
            task_id=task_id,
        )

    def query_status(self, external_id: str) -> PublishResult:
        token = self._access_token()
        with httpx.Client(timeout=30) as client:
            resp = client.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={"part": "status,snippet", "id": external_id},
                headers={"Authorization": f"Bearer {token}"},
            )
            if resp.status_code >= 400:
                return PublishResult(
                    ok=False, status="unknown", external_id=external_id,
                    detail=f"YouTube API HTTP {resp.status_code}",
                )
            items = resp.json().get("items") or []
            return PublishResult(
                ok=True,
                status="published" if items else "unknown",
                external_id=external_id,
                detail="YouTube 视频存在" if items else "YouTube 未找到视频",
                payload=items[0] if items else {},
            )
