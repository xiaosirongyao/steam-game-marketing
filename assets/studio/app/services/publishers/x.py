from __future__ import annotations

import uuid

import httpx

from app.config import settings
from app.models import ContentPack, Post
from app.services.publishers.base import (
    AuthStatus,
    Publisher,
    PublishResult,
    ValidationResult,
)
from app.utils import truncate


class XPublisher(Publisher):
    name = "x"
    mode = "live"
    supports_media = False
    supports_scheduling = False
    is_real = True
    official_docs = "https://docs.x.com/x-api"

    def auth_status(self, probe: bool = False) -> AuthStatus:
        configured = bool(settings.x_user_access_token)
        authorized = configured
        account = ""
        detail = "X OAuth2 用户令牌已配置" if configured else "缺少 X_USER_ACCESS_TOKEN"
        if probe and settings.x_user_access_token:
            try:
                with httpx.Client(timeout=30) as client:
                    resp = client.get(
                        "https://api.x.com/2/users/me",
                        headers={"Authorization": f"Bearer {settings.x_user_access_token}"},
                    )
                    resp.raise_for_status()
                    account = str((resp.json().get("data") or {}).get("username") or "")
                    authorized = True
                    detail = "X 令牌验证成功"
            except Exception as exc:  # noqa: BLE001
                authorized = False
                detail = f"X 令牌验证失败: {type(exc).__name__}"
        return AuthStatus(
            platform=self.platform,
            adapter=self.name,
            mode=self.mode,
            configured=configured,
            authorized=authorized,
            detail=detail,
            account=account,
            supports_auto_publish=True,
            supports_media=False,
            supports_scheduling=False,
            official_docs=self.official_docs,
        )

    def validate(self, post: Post, pack: ContentPack) -> ValidationResult:
        errors = []
        warnings = []
        if not post.variant_text.strip():
            errors.append("文案为空")
        if len(post.variant_text) > 280:
            errors.append("X 文案超过 280 字符")
        if post.video_path:
            warnings.append("直连 X 适配器仅发文本；视频请使用 Buffer 或 export")
        if not settings.x_user_access_token:
            errors.append("X_USER_ACCESS_TOKEN 未配置")
        return ValidationResult(ok=not errors, errors=errors, warnings=warnings)

    def create_task(
        self, post: Post, pack: ContentPack, task_id: str | None = None
    ) -> PublishResult:
        if not settings.enable_real_publishing:
            raise RuntimeError("X 真实发布被禁用：ENABLE_REAL_PUBLISHING=false")
        validation = self.validate(post, pack)
        if not validation.ok:
            raise RuntimeError("; ".join(validation.errors))
        task_id = task_id or uuid.uuid4().hex
        text = truncate(post.variant_text, 280)
        with httpx.Client(timeout=45) as client:
            resp = client.post(
                "https://api.x.com/2/tweets",
                headers={
                    "Authorization": f"Bearer {settings.x_user_access_token}",
                    "Content-Type": "application/json",
                },
                json={"text": text},
            )
            if resp.status_code >= 400:
                raise RuntimeError(f"X API {resp.status_code}: {resp.text[:300]}")
            data = resp.json()
        tweet_id = str((data.get("data") or {}).get("id", ""))
        return PublishResult(
            ok=True,
            status="published",
            external_id=tweet_id or None,
            detail="X API v2 文本发布成功（视频附件需 Buffer/官方媒体上传）",
            payload={"task_id": task_id, "response": data},
            task_id=task_id,
        )

    def query_status(self, external_id: str) -> PublishResult:
        with httpx.Client(timeout=30) as client:
            resp = client.get(
                f"https://api.x.com/2/tweets/{external_id}",
                headers={"Authorization": f"Bearer {settings.x_user_access_token}"},
            )
            if resp.status_code >= 400:
                return PublishResult(
                    ok=False, status="unknown", external_id=external_id,
                    detail=f"X API {resp.status_code}",
                )
            return PublishResult(
                ok=True, status="published", external_id=external_id,
                detail="X 推文存在", payload=resp.json(),
            )
