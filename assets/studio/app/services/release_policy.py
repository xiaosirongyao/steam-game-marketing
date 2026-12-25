from __future__ import annotations

from app.models import ContentPack, Post
from app.services.publishers.base import Publisher
from app.services.review import content_hash
from app.services.video import resolve_media_path
from app.utils import sha256_file, sha256_text


def release_fingerprint(post: Post, publisher: Publisher) -> str:
    path = resolve_media_path(post.video_path)
    if post.video_path and not (path and path.is_file()):
        raise ValueError("待发布视频文件不存在。")
    try:
        media_hash = sha256_file(path) if path else ""
    except OSError as exc:
        raise ValueError("无法读取待发布视频。") from exc
    return sha256_text(f"{publisher.mode}:{content_hash(post)}:{media_hash}")


def real_release_blocker(post: Post, pack: ContentPack, publisher: Publisher) -> str:
    if post.video_path and not publisher.supports_media:
        return "当前发布方式无法附带视频。"
    validation = publisher.validate(post, pack)
    if not validation.ok:
        return "；".join(validation.errors)
    checks = (pack.platform_variants or {}).get("_review", {}).get("policy_checks", {})
    try:
        fingerprint = release_fingerprint(post, publisher)
    except ValueError as exc:
        return str(exc)
    if checks.get(post.platform, {}).get("fingerprint") != fingerprint:
        return "当前成片和文案尚未完成该渠道的发布规则核对。"
    return ""
