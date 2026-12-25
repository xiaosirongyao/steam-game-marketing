from __future__ import annotations

import json
import logging
import uuid
from datetime import timedelta
from pathlib import Path
from threading import RLock

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import PROJECT_ROOT, settings
from app.constants import DAILY_PUBLISH_CAP, PLATFORM_LIMITS, PLATFORMS, SCHEDULE_OFFSETS_MINUTES
from app.models import (
    Asset, Approval, AssetAnalysis, ContentPack, MediaArtifact, Post,
    PostVersion, PublishTask,
)
from app.services.ai import AIError, generate_content
from app.services.ai_config import AIConfig, get_ai_config
from app.services.games import ensure_default_game
from app.services.highlight import HighlightError, build_highlight_master
from app.services.ingest import load_game_brief, scan_assets
from app.services.media import MediaError
from app.services.publishers import PublishRefused, _safety_check, get_publisher
from app.services.release_policy import real_release_blocker
from app.services.review import approved_version, content_hash, create_version
from app.services.state import audit, get_state, is_paused, set_state
from app.services.tracking import build_tracking_url as make_tracking_url
from app.services.video import VideoError, build_pack_videos, resolve_media_path
from app.services.vision import VisionError, VisionResult, analyze_asset
from app.services.visuals import build_covers, prepare_asset_visuals
from app.utils import sha256_text, slugify, truncate, utcnow

log = logging.getLogger(__name__)
asset_processing_lock = RLock()


def build_tracking_url(platform: str, pack_id: int, asset: Asset | None = None, game=None) -> str:
    return make_tracking_url(
        store_url=(game.store_url if game else settings.game_store_url),
        game_id=(game.game_id if game else "__default__"),
        platform=platform,
        content_id=f"pack{pack_id}_{platform}",
        term=(asset.kind if asset else ""),
    )


def _compose_text(platform: str, pack: ContentPack, ai_platforms: dict, url: str) -> tuple[str, str]:
    data = ai_platforms.get(platform) or {}
    if platform == "x":
        base = data.get("text") or f"{pack.hook}\n\nWishlist on Steam."
        budget = max(1, PLATFORM_LIMITS["x"] - len(url) - 1)
        if len(base) > budget:
            prefix = base[:budget].rstrip()
            if budget < len(base) and not base[budget].isspace():
                prefix = prefix.rsplit(maxsplit=1)[0] if any(c.isspace() for c in prefix) else prefix
            base = prefix
        return pack.title, f"{base}\n{url}"
    if platform == "youtube_shorts":
        title = data.get("title") or pack.title
        desc = data.get("description") or pack.body
        if pack.ai_provider != "editorial":
            desc += f"\n\n{url}"
        return truncate(title, 100), desc
    if platform == "tiktok":
        caption = data.get("caption") or pack.hook
        if pack.ai_provider != "editorial":
            caption += f"\n{url}"
        return pack.title, truncate(caption, PLATFORM_LIMITS["tiktok"])
    return pack.title, f"{pack.body}\n\n{url}"


def create_pack_posts(db: Session, pack: ContentPack, asset: Asset, game) -> None:
    for platform in PLATFORMS:
        url = build_tracking_url(platform, pack.id, asset, game=game)
        title, text = _compose_text(platform, pack, pack.platform_variants, url)
        db.add(Post(
            pack_id=pack.id, platform=platform, title=title, variant_text=text,
            tracking_url=url, status="pending_approval",
            publisher="mock",
            max_attempts=settings.max_publish_retries,
            idempotency_key=f"pack:{pack.id}:{platform}",
        ))
    db.flush()


def _rel_path(path: str | Path) -> str:
    p = Path(path)
    try:
        return str(p.resolve().relative_to(PROJECT_ROOT)).replace("\\", "/")
    except ValueError:
        return str(p).replace("\\", "/")


def upsert_media_artifact(
    db: Session,
    asset: Asset,
    path: str | None,
    kind: str,
    *,
    pack: ContentPack | None = None,
    platform: str = "",
    meta: dict | None = None,
) -> MediaArtifact | None:
    if not path:
        return None
    rel = _rel_path(path)
    row = db.scalar(
        select(MediaArtifact).where(
            MediaArtifact.asset_id == asset.id, MediaArtifact.path == rel
        )
    )
    if row is None:
        row = MediaArtifact(asset_id=asset.id, path=rel)
        db.add(row)
    row.pack_id = pack.id if pack else row.pack_id
    row.kind = kind
    row.platform = platform
    row.meta_json = meta or row.meta_json or {}
    db.flush()
    return row


def _save_copy_json(
    db: Session,
    asset: Asset,
    pack: ContentPack,
    result,
    vision: VisionResult | None,
    covers: dict[str, str],
    highlight: dict | None = None,
) -> Path:
    settings.content_path.mkdir(parents=True, exist_ok=True)
    artifacts = db.scalars(
        select(MediaArtifact).where(MediaArtifact.pack_id == pack.id)
    ).all()
    payload = {
        "pack_id": pack.id,
        "status": pack.status,
        "created_at": utcnow().isoformat() + "Z",
        "asset": {
            "id": asset.id,
            "asset_uid": (asset.meta_json or {}).get("asset_uid"),
            "filename": asset.filename,
            "rel_path": asset.rel_path,
            "kind": asset.kind,
            "duration": asset.duration,
            "width": asset.width,
            "height": asset.height,
            "simulated": bool((asset.meta_json or {}).get("simulated")),
        },
        "ai": {
            "text_provider": result.provider,
            "text_model": result.model,
            "vision": vision.to_dict() if vision else None,
        },
        "copy": {
            "title": pack.title,
            "hook": pack.hook,
            "body": pack.body,
            "hashtags": pack.hashtags,
            "highlights": pack.highlights,
            "video_edit_notes": pack.video_edit_notes,
            "compliance_notes": pack.compliance_notes,
            "platforms": pack.platform_variants,
        },
        "posts": [
            {
                "platform": post.platform,
                "status": post.status,
                "text": post.variant_text,
                "tracking_url": post.tracking_url,
                "video_path": post.video_path,
            }
            for post in pack.posts
        ],
        "media": [
            {"kind": row.kind, "platform": row.platform, "path": row.path}
            for row in artifacts
        ],
        "covers": covers,
        "highlight": highlight,
    }
    path = settings.content_path / f"pack_{pack.id}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def process_asset(db: Session, asset: Asset, force: bool = False) -> ContentPack | None:
    brief = load_game_brief()
    game = ensure_default_game(db)
    config = get_ai_config(db)
    nonce = f":re{utcnow().strftime('%Y%m%d%H%M%S')}" if force else ""
    dedupe_key = sha256_text(
        f"{asset.sha256}:{settings.game_name}:{config.text_provider}:{config.text_model}:"
        f"{config.vision_provider}:{config.vision_model}:{config.max_frames}:v3{nonce}"
    )
    existing = None if force else db.scalar(
        select(ContentPack).where(ContentPack.dedupe_key == dedupe_key)
    )
    if existing:
        asset.status = "analyzed"
        db.commit()
        return existing

    visual_meta: dict = {"frames": [], "preview": None, "thumbnail": None}
    vision: VisionResult | None = None
    highlight_info = None
    source_override = None
    if asset.kind in {"video", "image"}:
        asset.status = "analyzing"
        db.commit()
        if (settings.auto_highlight and asset.kind == "video"
                and (asset.duration or 0) >= settings.highlight_min_source_seconds):
            try:
                highlight_info = build_highlight_master(asset)
                if highlight_info:
                    source_override = resolve_media_path(highlight_info["path"])
            except (HighlightError, MediaError, OSError) as exc:
                log.warning("自动高光失败 asset=%s: %s", asset.id, exc)
                audit(db, "system", "highlight_failed", "asset", asset.id, {"error": str(exc)[:300]})
        try:
            visual_meta = prepare_asset_visuals(
                asset, config.max_frames, source_override=source_override,
                duration_limit=min(settings.max_short_video_seconds, 30) if settings.auto_build_videos else None,
            )
            for frame in visual_meta["frames"]:
                upsert_media_artifact(
                    db, asset, frame["path"], "keyframe",
                    meta={"timestamp": frame["timestamp"], "index": frame["index"]},
                )
            upsert_media_artifact(db, asset, visual_meta.get("preview"), "preview")
            upsert_media_artifact(db, asset, visual_meta.get("thumbnail"), "thumbnail")
            db.commit()
        except Exception as exc:  # noqa: BLE001
            asset.status = "failed"
            asset.error = f"关键帧/预览生成失败: {str(exc)[:800]}"
            audit(db, "system", "visual_artifacts_failed", "asset", asset.id, {"error": str(exc)[:300]})
            db.commit()
            return None
        try:
            if config.vision_provider != "local":
                vision = analyze_asset(db, asset, config, visual_meta["frames"])
        except VisionError as exc:
            asset.status = "failed"
            asset.error = str(exc)[:1500]
            audit(
                db, "system", "vision_failed", "asset", asset.id,
                {"provider": config.vision_provider, "model": config.vision_model,
                 "error": str(exc)[:400]},
            )
            db.commit()
            return None
    else:
        # Text devlogs have no frames. They are clearly marked as not visually analyzed.
        vision = None

    try:
        result = generate_content(asset, brief, vision=vision, config=config)
    except AIError as exc:
        asset.status = "failed"
        asset.error = str(exc)[:1000]
        audit(db, "system", "ai_failed", "asset", asset.id, {"error": str(exc)[:300]})
        db.commit()
        return None

    pack = ContentPack(
        asset_id=asset.id,
        game_id=game.game_id,
        title=result.title,
        hook=result.hook,
        body=result.body,
        hashtags=result.hashtags,
        highlights=result.highlights,
        video_edit_notes=result.video_edit_notes,
        platform_variants=result.platforms,
        compliance_notes=result.compliance_notes,
        ai_provider=result.provider,
        ai_model=result.model,
        dedupe_key=dedupe_key,
        status="pending_review",
    )
    db.add(pack)
    db.flush()
    # Attach extracted keyframes/preview/thumbnail to the latest pack for review UI.
    for artifact in db.scalars(
        select(MediaArtifact).where(
            MediaArtifact.asset_id == asset.id,
            MediaArtifact.kind.in_(("keyframe", "preview", "thumbnail")),
        )
    ).all():
        artifact.pack_id = pack.id
    db.flush()

    create_pack_posts(db, pack, asset, game)

    covers: dict[str, str] = {}
    if visual_meta.get("frames"):
        covers = build_covers(asset, visual_meta["frames"], pack.title, pack_id=pack.id)
        for orientation, cover_path in covers.items():
            upsert_media_artifact(
                db, asset, cover_path, f"cover_{orientation}", pack=pack,
                meta={"cta": "Wishlist on Steam"},
            )

    if highlight_info:
        upsert_media_artifact(
            db, asset, highlight_info["path"], "highlight_master", pack=pack,
            meta={"segments": highlight_info["segments"], "selection": highlight_info["selection"],
                  "candidate_count": highlight_info["candidate_count"]},
        )

    if settings.auto_build_videos and asset.kind != "text":
        try:
            media = build_pack_videos(db, asset, pack, source_override=source_override)
            by_path: dict[str, list[str]] = {}
            for platform, video_path in media.items():
                if platform.startswith("_"):
                    continue
                by_path.setdefault(video_path, []).append(platform)
            for video_path, platforms in by_path.items():
                orientation = "9:16" if "vertical" in video_path else "16:9"
                upsert_media_artifact(
                    db, asset, video_path, "cut", pack=pack, platform=orientation,
                    meta={"platforms": platforms},
                )
            for post in pack.posts:
                if post.video_path:
                    srt = str(Path(post.video_path).with_suffix(".srt"))
                    upsert_media_artifact(
                        db, asset, srt, "captions", pack=pack, platform=post.platform
                    )
        except VideoError as exc:
            note = f"视频生成失败：{str(exc)[:300]}。文案仍可审批，可稍后重试。"
            for post in pack.posts:
                post.error = note
            audit(db, "system", "video_failed", "pack", pack.id, {"error": str(exc)[:300]})

    copy_path = _save_copy_json(db, asset, pack, result, vision, covers, highlight_info)
    upsert_media_artifact(db, asset, str(copy_path), "copy_json", pack=pack)

    asset.status = "analyzed"
    asset.error = None
    audit(
        db, "system", "content_generated", "pack", pack.id,
        {
            "asset_id": asset.id,
            "text_provider": result.provider,
            "text_model": result.model,
            "vision_provider": vision.provider if vision else None,
            "vision_model": vision.model if vision else None,
            "vision_simulated": vision.simulated if vision else None,
            "frames": len(visual_meta.get("frames", [])),
            "status": pack.status,
        },
    )
    db.commit()
    log.info(
        "已生成内容包 #%s（素材 %s, vision=%s, frames=%s）",
        pack.id, asset.filename, vision.model if vision else "none",
        len(visual_meta.get("frames", [])),
    )
    return pack


def process_new_assets(db: Session) -> dict:
    with asset_processing_lock:
        return _process_new_assets(db)


def _process_new_assets(db: Session) -> dict:
    scan = scan_assets(db, trigger="pipeline")
    new_assets = db.scalars(
        select(Asset).where(Asset.status == "new").order_by(Asset.id)
    ).all()
    generated, failed = [], []
    for asset in new_assets:
        pack = process_asset(db, asset)
        if pack:
            generated.append(pack.id)
        else:
            failed.append(asset.id)
    set_state(db, "last_scan_at", utcnow().isoformat())
    db.commit()
    return {
        "scan": scan,
        "generated_packs": generated,
        "failed_assets": failed,
    }


def approve_pack(db: Session, pack_id: int, actor: str, note: str = "") -> dict:
    pack = db.get(ContentPack, pack_id)
    if pack is None:
        raise ValueError("内容包不存在")
    if (pack.platform_variants or {}).get("_review", {}).get("replaced_by"):
        raise ValueError("请使用替换后的新版本")
    if pack.status not in {"pending", "pending_review"}:
        raise ValueError(
            f"内容包当前状态为 {pack.status}，只有 pending / pending_review 可以批准"
        )
    now = utcnow()
    posts = db.scalars(select(Post).where(Post.pack_id == pack.id, Post.platform.in_(PLATFORMS))).all()
    if not posts:
        raise ValueError("内容包没有可发布渠道")
    for post in posts:
        post.scheduled_at = post.scheduled_at or (
            now + timedelta(minutes=SCHEDULE_OFFSETS_MINUTES.get(post.platform, 30))
        )
        create_version(db, post, actor, note=note, approved=True)
        post.status = "approved"
        post.error = None
    pack.status = "approved"
    pack.approved_by = actor
    pack.approved_at = now
    db.add(Approval(pack_id=pack.id, action="approve", actor=actor, note=note[:1000]))
    audit(db, actor, "pack_approved", "pack", pack.id, {"note": note[:500], "posts": len(posts)})
    db.commit()
    return {
        "pack_id": pack.id,
        "status": pack.status,
        "posts": len(posts),
        "auto_publish": settings.auto_publish,
        "scheduled_at": min((p.scheduled_at for p in posts), default=None),
    }


def reject_pack(db: Session, pack_id: int, actor: str, reason: str = "") -> dict:
    pack = db.get(ContentPack, pack_id)
    if pack is None:
        raise ValueError("内容包不存在")
    if pack.status == "published":
        raise ValueError("已发布内容不能拒绝")
    pack.status = "rejected"
    pack.rejected_reason = reason[:2000]
    for post in pack.posts:
        if post.status not in {"published", "exported", "draft"}:
            post.status = "cancelled"
        for version in post.versions:
            version.is_approved = False
    db.add(Approval(pack_id=pack.id, action="reject", actor=actor, note=reason[:1000]))
    audit(db, actor, "pack_rejected", "pack", pack.id, {"reason": reason[:500]})
    db.commit()
    return {"pack_id": pack.id, "status": pack.status}


def _published_last_24h(db: Session, platform: str) -> int:
    since = utcnow() - timedelta(hours=24)
    return int(
        db.scalar(
            select(func.count(Post.id)).where(
                Post.platform == platform,
                Post.status == "published",
                Post.published_at >= since,
            )
        )
        or 0
    )


def publish_post(db: Session, post_id: int, actor: str = "scheduler") -> dict:
    post = db.scalar(
        select(Post).where(Post.id == post_id).with_for_update().execution_options(populate_existing=True)
    )
    if post is None:
        return {"post_id": post_id, "ok": False, "reason": "帖子不存在"}
    if post.platform not in PLATFORMS:
        return {"post_id": post_id, "ok": False, "reason": "该渠道已退出发布流程"}
    pack = db.get(ContentPack, post.pack_id)
    if pack is None:
        return {"post_id": post_id, "ok": False, "reason": "内容包不存在"}
    if (pack.platform_variants or {}).get("_review", {}).get("replaced_by"):
        return {"post_id": post_id, "ok": False, "reason": "请使用替换后的新版本"}
    if post.status == "published":
        task = db.scalar(
            select(PublishTask)
            .where(PublishTask.post_id == post.id)
            .order_by(PublishTask.id.desc())
        )
        return {
            "post_id": post.id, "ok": True, "reason": "已发布，跳过重复任务",
            "task_id": task.task_id if task else None,
        }
    if post.status in {"draft", "exported"}:
        task = db.scalar(
            select(PublishTask)
            .where(PublishTask.post_id == post.id)
            .order_by(PublishTask.id.desc())
        )
        return {
            "post_id": post.id, "ok": True, "reason": f"已完成（{post.status}），跳过",
            "task_id": task.task_id if task else None,
        }
    if post.status not in {"approved", "scheduled"}:
        if post.status == "pending_approval":
            return {"post_id": post.id, "ok": False, "reason": "帖子未获批准，禁止发布"}
        return {"post_id": post.id, "ok": False, "reason": f"状态 {post.status} 不允许发布"}
    if is_paused(db):
        return {"post_id": post.id, "ok": False, "reason": "系统已暂停"}
    try:
        _safety_check(post, pack)
    except PublishRefused as exc:
        return {"post_id": post.id, "ok": False, "reason": str(exc)}

    version = approved_version(db, post.id)
    if version is None:
        return {
            "post_id": post.id,
            "ok": False,
            "reason": "没有已批准的固定版本；请先逐条或整包批准",
        }
    if version.content_hash != content_hash(post):
        return {
            "post_id": post.id,
            "ok": False,
            "reason": "内容在批准后被修改，当前版本未获批准，禁止发布",
        }

    cap = DAILY_PUBLISH_CAP.get(post.platform)
    if cap is not None and _published_last_24h(db, post.platform) >= cap:
        audit(db, actor, "publish_capped", "post", post.id, {"platform": post.platform, "cap": cap})
        db.commit()
        return {"post_id": post.id, "ok": False, "reason": f"达到 24 小时平台限流上限 {cap}"}

    decision = get_publisher(post.platform)
    task = db.scalar(
        select(PublishTask).where(
            PublishTask.post_id == post.id, PublishTask.version_id == version.id
        )
    )
    if task and task.status == "succeeded":
        post.status = "exported" if task.mode == "export" else "published"
        post.external_id = post.external_id or task.external_id
        db.commit()
        return {
            "post_id": post.id, "ok": True, "status": post.status,
            "task_id": task.task_id, "reason": "固定版本已有成功发布任务，跳过重复请求",
        }
    if task and task.status == "running":
        return {
            "post_id": post.id, "ok": False, "task_id": task.task_id,
            "reason": "该固定版本的发布任务正在执行，拒绝重复提交",
        }
    if task and task.status == "cancelled":
        return {"post_id": post.id, "ok": False, "reason": "发布任务已取消"}

    if settings.enable_real_publishing and decision.publisher.is_real:
        if reason := real_release_blocker(post, pack, decision.publisher):
            return {"post_id": post.id, "ok": False, "reason": reason}

    if task is None:
        task = PublishTask(
            task_id=uuid.uuid4().hex,
            post_id=post.id,
            version_id=version.id,
            platform=post.platform,
            adapter=decision.publisher.name,
            mode=decision.publisher.mode,
            status="queued",
            idempotency_key=f"post:{post.id}:v{version.version}:{decision.publisher.name}",
            request_json={
                "post_id": post.id,
                "version": version.version,
                "platform": post.platform,
                "adapter": decision.publisher.name,
                "mode": decision.publisher.mode,
            },
            attempts=0,
        )
        db.add(task)
        db.flush()

    task.status = "running"
    task.attempts += 1
    task.started_at = utcnow()
    task.finished_at = None
    post.status = "publishing"
    post.attempts += 1
    post.last_attempt_at = utcnow()
    post.publisher = decision.publisher.name
    db.commit()

    try:
        result = decision.publisher.create_task(post, pack, task_id=task.task_id)
    except Exception as exc:  # noqa: BLE001
        error = _sanitize_error(str(exc))
        task.status = "failed"
        task.error = error[:2000]
        task.finished_at = utcnow()
        post.error = error[:2000]
        post.status = "failed" if post.attempts >= post.max_attempts else "approved"
        if post.attempts < post.max_attempts:
            post.scheduled_at = utcnow() + timedelta(
                seconds=settings.publish_retry_delay_seconds * post.attempts
            )
        pack.status = "approved"
        audit(
            db, actor, "publish_failed", "post", post.id,
            {"platform": post.platform, "attempt": post.attempts,
             "error": error[:300], "task_id": task.task_id},
        )
        db.commit()
        return {
            "post_id": post.id, "ok": False, "reason": error[:300],
            "retry_scheduled": post.attempts < post.max_attempts,
            "task_id": task.task_id,
        }

    task.external_id = result.external_id
    task.response_json = result.payload or {}
    task.status = "succeeded" if result.ok else "failed"
    task.error = None if result.ok else result.detail[:2000]
    task.finished_at = utcnow()
    post.external_id = result.external_id
    post.error = None if result.ok else result.detail[:2000]
    post.status = result.status if result.ok else "failed"
    if result.status == "published":
        post.published_at = utcnow()
        set_state(db, "last_publish_at", utcnow().isoformat())
    audit(
        db, actor, "publish_ok", "post", post.id,
        {
            "platform": post.platform,
            "publisher": post.publisher,
            "status": result.status,
            "external_id": result.external_id,
            "detail": result.detail[:300],
            "task_id": task.task_id,
        },
    )
    _refresh_pack_status(db, pack)
    db.commit()
    return {
        "post_id": post.id,
        "ok": result.ok,
        "status": post.status,
        "detail": result.detail[:300],
        "task_id": task.task_id,
        "external_id": result.external_id,
    }


def query_publish_status(db: Session, task_id: str, actor: str = "api") -> dict:
    task = db.scalar(select(PublishTask).where(PublishTask.task_id == task_id))
    if not task:
        return {"ok": False, "reason": "发布任务不存在"}
    if task.platform not in PLATFORMS:
        return {"ok": False, "reason": "该渠道已退出发布流程"}
    post = db.get(Post, task.post_id)
    if not post:
        return {"ok": False, "reason": "帖子不存在"}
    decision = get_publisher(post.platform)
    try:
        result = decision.publisher.query_status(task.external_id or "")
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "task_id": task_id, "reason": _sanitize_error(str(exc))[:300]}
    task.response_json = result.payload or task.response_json
    if result.ok and result.status in {"published", "sent"}:
        task.status = "succeeded"
        post.status = "published"
        post.published_at = post.published_at or utcnow()
    audit(db, actor, "publish_status_queried", "publish_task", task.id, {"status": result.status})
    db.commit()
    return {
        "ok": result.ok, "task_id": task.task_id, "status": result.status,
        "external_id": task.external_id, "detail": result.detail[:300],
    }


def _refresh_pack_status(db: Session, pack: ContentPack) -> None:
    statuses = {p.status for p in pack.posts if p.platform in PLATFORMS}
    terminal_ok = {"published", "draft", "exported"}
    if statuses and statuses.issubset(terminal_ok | {"cancelled"}):
        if statuses & terminal_ok:
            pack.status = "published"
    elif "failed" in statuses and statuses.issubset({"failed", "published", "draft", "exported", "cancelled"}):
        pack.status = "failed"


def _sanitize_error(message: str) -> str:
    cleaned = message
    secrets_to_hide = [
        settings.api_key,
        settings.openai_api_key,
        settings.buffer_access_token,
        settings.x_user_access_token,
        settings.youtube_client_secret,
        settings.tiktok_access_token,
        settings.discord_bot_token,
    ]
    for secret in secrets_to_hide:
        if secret and len(secret) >= 6:
            cleaned = cleaned.replace(secret, "***")
    return cleaned


def publish_due(db: Session, actor: str = "scheduler", limit: int = 20) -> dict:
    if is_paused(db):
        return {"ok": False, "reason": "系统已暂停", "processed": []}
    now = utcnow()
    posts = db.scalars(
        select(Post)
        .where(
            Post.platform.in_(PLATFORMS),
            Post.status.in_(("approved", "scheduled")),
            Post.scheduled_at <= now,
        )
        .order_by(Post.scheduled_at, Post.id)
        .limit(limit)
    ).all()
    results = []
    for post in posts:
        results.append(publish_post(db, post.id, actor))
    return {"ok": True, "processed": results, "count": len(results)}


def recover_stale_publishing(db: Session, older_than_minutes: int = 10) -> int:
    cutoff = utcnow() - timedelta(minutes=older_than_minutes)
    stale = db.scalars(
        select(Post).where(Post.platform.in_(PLATFORMS), Post.status == "publishing", Post.last_attempt_at < cutoff)
    ).all()
    for post in stale:
        post.status = "failed"
        post.error = "发布过程中断（可能已发送），系统不会自动重试；请人工核对后手动重试。"
        task = db.scalar(
            select(PublishTask).where(
                PublishTask.post_id == post.id, PublishTask.status == "running"
            )
        )
        if task:
            task.status = "failed"
            task.error = "发布过程中断，需人工核对"
            task.finished_at = utcnow()
        audit(db, "system", "stale_publishing", "post", post.id, {})
    if stale:
        db.commit()
    return len(stale)


def publish_now(db: Session, post_id: int, actor: str) -> dict:
    post = db.get(Post, post_id)
    if post is None:
        return {"post_id": post_id, "ok": False, "reason": "帖子不存在"}
    if post.platform not in PLATFORMS:
        return {"post_id": post_id, "ok": False, "reason": "该渠道已退出发布流程"}
    if post.status == "failed":
        post.status = "approved"
        post.attempts = 0
        post.error = None
        db.commit()
    return publish_post(db, post_id, actor)


def pack_detail(db: Session, pack_id: int) -> ContentPack | None:
    return db.get(ContentPack, pack_id)
