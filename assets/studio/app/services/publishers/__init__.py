from __future__ import annotations

from dataclasses import dataclass

from app.config import settings
from app.constants import PLATFORMS, PUBLISHABLE_STATUSES
from app.models import ContentPack, Post
from app.services.publishers.base import Publisher, PublishResult
from app.services.publishers.buffer import BufferPublisher
from app.services.publishers.export import ExportPublisher
from app.services.publishers.mock import MockPublisher
from app.services.publishers.x import XPublisher
from app.services.publishers.youtube import YouTubePublisher


class PublishRefused(RuntimeError):
    pass


def _safety_check(post: Post, pack: ContentPack) -> None:
    if post.status not in PUBLISHABLE_STATUSES:
        raise PublishRefused(f"帖子 #{post.id} 未获批准，当前状态: {post.status}")
    if pack.status != "approved" and pack.approved_at is None:
        raise PublishRefused(f"内容包 #{pack.id} 未获批准，当前状态: {pack.status}")
    if settings.emergency_pause:
        raise PublishRefused("EMERGENCY_PAUSE 已开启，发布被阻止")


@dataclass
class PublisherDecision:
    publisher: Publisher
    note: str = ""
    requested_mode: str = ""


def _platform_mode(platform: str) -> str:
    return {
        "x": settings.x_mode,
        "youtube_shorts": settings.youtube_mode,
        "tiktok": settings.tiktok_mode,
    }.get(platform, "mock").lower()


def get_publisher(platform: str) -> PublisherDecision:
    if platform not in PLATFORMS:
        raise PublishRefused("该渠道已退出发布流程")
    if settings.mock_mode:
        return PublisherDecision(
            MockPublisher(platform),
            "MOCK_MODE=true：所有真实平台请求被强制替换为本地模拟",
            "mock",
        )
    mode = _platform_mode(platform)
    if platform == "tiktok" and mode in {"buffer", "live"}:
        return PublisherDecision(ExportPublisher(platform), "导出视频，在 TikTok 打开自有品牌推广标记后发布", mode)
    if mode == "mock":
        return PublisherDecision(MockPublisher(platform), "本地模拟发布，不联网", mode)
    if mode == "export":
        return PublisherDecision(ExportPublisher(platform), "导出人工上传包", mode)
    if mode == "buffer":
        return PublisherDecision(
            BufferPublisher(platform),
            "Buffer 官方 GraphQL API（支持 X/YouTube/TikTok）",
            mode,
        )
    if mode == "live":
        if platform == "x":
            return PublisherDecision(XPublisher(platform), "X API v2 直连（文本）", mode)
        if platform == "youtube_shorts":
            return PublisherDecision(YouTubePublisher(platform), "YouTube Data API v3 直连", mode)
        return PublisherDecision(ExportPublisher(platform), "该平台未实现直连，转为导出", "export")
    return PublisherDecision(MockPublisher(platform), f"未知模式 {mode}，安全回退 mock", "mock")


def all_publisher_statuses(probe: bool = False) -> list[dict]:
    results = []
    for platform in PLATFORMS:
        decision = get_publisher(platform)
        try:
            auth = decision.publisher.auth_status(probe=probe).to_dict()
        except Exception as exc:  # noqa: BLE001
            auth = {
                "platform": platform,
                "adapter": decision.publisher.name,
                "mode": decision.publisher.mode,
                "configured": False,
                "authorized": False,
                "detail": f"授权检查失败: {type(exc).__name__}",
            }
        auth["note"] = decision.note
        auth["requested_mode"] = decision.requested_mode
        auth["mock_mode"] = settings.mock_mode
        results.append(auth)
    return results


__all__ = [
    "Publisher",
    "PublishResult",
    "PublishRefused",
    "PublisherDecision",
    "get_publisher",
    "all_publisher_statuses",
    "MockPublisher",
    "ExportPublisher",
    "XPublisher",
    "YouTubePublisher",
    "BufferPublisher",
    "_safety_check",
]
