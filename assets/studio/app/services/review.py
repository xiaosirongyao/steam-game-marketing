from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.constants import PLATFORM_LIMITS, PLATFORMS, SCHEDULE_OFFSETS_MINUTES
from app.models import Approval, Asset, ContentPack, Post, PostVersion
from app.services.state import audit
from app.utils import sha256_text, truncate, utcnow

log = logging.getLogger(__name__)


class ReviewError(ValueError):
    pass


def content_hash(post: Post) -> str:
    return sha256_text(
        "|".join(
            [
                post.platform,
                post.title or "",
                post.variant_text or "",
                post.video_path or "",
                post.tracking_url or "",
            ]
        )
    )


def latest_version(db: Session, post_id: int) -> PostVersion | None:
    return db.scalar(
        select(PostVersion)
        .where(PostVersion.post_id == post_id)
        .order_by(PostVersion.version.desc())
        .limit(1)
    )


def approved_version(db: Session, post_id: int) -> PostVersion | None:
    return db.scalar(
        select(PostVersion)
        .where(PostVersion.post_id == post_id, PostVersion.is_approved.is_(True))
        .order_by(PostVersion.version.desc())
        .limit(1)
    )


def _validate_content(post: Post) -> None:
    if not (post.variant_text or "").strip():
        raise ReviewError("文案不能为空")
    if post.platform == "x" and len(post.variant_text) > PLATFORM_LIMITS["x"]:
        raise ReviewError("X 文案超过 280 字符")
    if post.platform in {"youtube_shorts", "tiktok"} and not post.video_path:
        raise ReviewError(f"{post.platform} 必须包含视频")


def create_version(
    db: Session,
    post: Post,
    actor: str,
    note: str = "",
    approved: bool = False,
) -> PostVersion:
    current = latest_version(db, post.id)
    version_number = 1 if not current else current.version + 1
    db.execute(
        update(PostVersion)
        .where(PostVersion.post_id == post.id, PostVersion.is_approved.is_(True))
        .values(is_approved=False)
    )
    version = PostVersion(
        post_id=post.id,
        version=version_number,
        title=post.title,
        text=post.variant_text,
        video_path=post.video_path,
        tracking_url=post.tracking_url,
        scheduled_at=post.scheduled_at,
        content_hash=content_hash(post),
        note=note[:2000],
        created_by=actor[:120],
        is_approved=approved,
        approved_by=actor[:120] if approved else None,
        approved_at=utcnow() if approved else None,
    )
    db.add(version)
    db.flush()
    db.expire(post, ["versions"])
    return version


def approve_post(db: Session, post_id: int, actor: str, note: str = "") -> PostVersion:
    post = db.get(Post, post_id)
    if not post or post.platform not in PLATFORMS:
        raise ReviewError("帖子不存在")
    if post.status == "published":
        raise ReviewError("已发布内容不能再次批准")
    if post.status in {"draft", "exported"}:
        raise ReviewError("该任务已生成草稿/导出，不可重新批准")
    _validate_content(post)
    pack = db.get(ContentPack, post.pack_id)
    if not pack:
        raise ReviewError("内容包不存在")
    if (pack.platform_variants or {}).get("_review", {}).get("replaced_by"):
        raise ReviewError("请使用替换后的新版本")
    if not post.scheduled_at:
        post.scheduled_at = utcnow() + timedelta(
            minutes=SCHEDULE_OFFSETS_MINUTES.get(post.platform, 30)
        )
    version = create_version(db, post, actor, note=note, approved=True)
    post.status = "approved"
    post.error = None
    pack.status = "approved"
    if not pack.approved_at:
        pack.approved_at = utcnow()
        pack.approved_by = actor[:120]
    db.add(
        Approval(
            pack_id=pack.id, post_id=post.id, action="post_approve",
            actor=actor[:120], note=note[:1000],
        )
    )
    audit(
        db, actor, "post_approved", "post", post.id,
        {"version": version.version, "hash": version.content_hash, "note": note[:300]},
    )
    db.commit()
    return version


def reject_post(db: Session, post_id: int, actor: str, reason: str = "") -> Post:
    post = db.get(Post, post_id)
    if not post or post.platform not in PLATFORMS:
        raise ReviewError("帖子不存在")
    if post.status == "published":
        raise ReviewError("已发布内容不能拒绝")
    for old in post.versions:
        if old.is_approved:
            old.is_approved = False
    post.status = "rejected"
    post.error = reason[:2000]
    db.add(
        Approval(
            pack_id=post.pack_id, post_id=post.id, action="post_reject",
            actor=actor[:120], note=reason[:1000],
        )
    )
    audit(db, actor, "post_rejected", "post", post.id, {"reason": reason[:300]})
    db.commit()
    return post


def edit_post(
    db: Session,
    post_id: int,
    actor: str,
    *,
    title: str | None = None,
    text: str | None = None,
    scheduled_at=None,
    note: str = "",
) -> PostVersion:
    post = db.get(Post, post_id)
    if not post or post.platform not in PLATFORMS:
        raise ReviewError("帖子不存在")
    if post.status == "published":
        raise ReviewError("已发布内容不能修改")
    if title is not None:
        post.title = truncate(title.strip(), 300)
    if text is not None:
        post.variant_text = text.strip()
    if scheduled_at is not None:
        post.scheduled_at = scheduled_at
    post.status = "pending_approval"
    post.error = None
    _validate_content(post)
    version = create_version(db, post, actor, note=note, approved=False)
    db.add(
        Approval(
            pack_id=post.pack_id, post_id=post.id, action="post_edit",
            actor=actor[:120], note=note[:1000],
        )
    )
    audit(
        db, actor, "post_edited", "post", post.id,
        {"version": version.version, "note": note[:300]},
    )
    db.commit()
    return version


def regenerate_post(db: Session, post_id: int, actor: str, note: str = "") -> ContentPack | None:
    post = db.get(Post, post_id)
    if not post or post.platform not in PLATFORMS:
        raise ReviewError("帖子不存在")
    if post.status == "published":
        raise ReviewError("已发布内容不能重新生成")
    pack = db.get(ContentPack, post.pack_id)
    if not pack or not pack.asset_id:
        raise ReviewError("内容包没有关联素材")
    asset = db.get(Asset, pack.asset_id)
    if not asset:
        raise ReviewError("素材不存在")
    pack.status = "rejected"
    pack.rejected_reason = f"重新生成（{actor}）：{note[:500]}"
    for item in pack.posts:
        if item.status != "published":
            item.status = "cancelled"
    db.add(
        Approval(
            pack_id=pack.id, post_id=post.id, action="regenerate",
            actor=actor[:120], note=note[:1000],
        )
    )
    db.commit()

    from app.services.pipeline import process_asset

    new_pack = process_asset(db, asset, force=True)
    if new_pack:
        audit(
            db, actor, "post_regenerated", "post", post.id,
            {"old_pack": pack.id, "new_pack": new_pack.id},
        )
        db.commit()
    return new_pack


def review_queue(
    db: Session,
    status: str | None = None,
    platform: str | None = None,
    limit: int = 100,
) -> list[Post]:
    stmt = select(Post).where(Post.platform.in_(PLATFORMS)).order_by(Post.scheduled_at.desc().nullslast(), Post.id.desc()).limit(limit)
    if status:
        stmt = stmt.where(Post.status == status)
    if platform:
        stmt = stmt.where(Post.platform == platform)
    return list(db.scalars(stmt).all())


def review_stats(db: Session) -> dict:
    rows = db.execute(
        select(Post.status, func.count(Post.id)).where(Post.platform.in_(PLATFORMS)).group_by(Post.status)
    ).all()
    return {status: count for status, count in rows}
