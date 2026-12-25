from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.constants import FEEDBACK_CATEGORIES, PLATFORMS
from app.db import get_db
from app.models import (
    Approval,
    Asset,
    AssetAnalysis,
    AuditLog,
    ContentPack,
    Feedback,
    FeedbackDetail,
    MediaArtifact,
    Post,
    PostVersion,
    PublishTask,
    WeeklyReport,
)
from app.schemas import (
    AIConfigRequest,
    ApproveRequest,
    DiscordPauseRequest,
    DiscordReportRequest,
    DiscordSummaryRequest,
    EditorialManifest,
    EditorialPolicyCheckRequest,
    EditorialReleaseRequest,
    FeedbackRequest,
    FeedbackStatusRequest,
    PauseRequest,
    PublishNowRequest,
    PostEditRequest,
    RejectRequest,
    ReportRequest,
)
from app.security import api_key_valid, hash_author, require_session_or_api, session_username
from app.services.ai_config import get_ai_config, save_ai_config
from app.services.analytics import (
    analytics_summary,
    generate_ai_insights,
    generate_daily_report,
    generate_weekly_report,
)
from app.services.community import (
    create_report,
    daily_summary,
    discord_settings,
    set_discord_paused,
)
from app.services.pipeline import (
    approve_pack,
    query_publish_status,
    process_asset,
    process_new_assets,
    publish_due,
    publish_now,
    reject_pack,
)
from app.services.publishers import all_publisher_statuses, get_publisher
from app.services.operations import approve_and_release, import_editorial, release_blocker, release_preview
from app.services.release_policy import release_fingerprint
from app.services.review import (
    ReviewError,
    approve_post,
    edit_post,
    regenerate_post,
    reject_post,
    review_queue,
    review_stats,
)
from app.services.scheduler import tick
from app.services.state import audit, is_paused, pause, set_state
from app.services.games import ensure_default_game, list_games, parse_steam_app_id
from app.services.social_import import (
    demo_social_csv,
    import_social_bytes,
    import_social_directory,
    import_social_path,
)
from app.services.steam_import import import_csv_bytes, import_csv_path, import_directory
from app.services.tracking import build_tracking_url, links_for_pack
from app.services.vision import VisionError, check_model_capability, list_ollama_models
from app.utils import iso, utcnow

router = APIRouter(prefix="/api", tags=["api"], dependencies=[Depends(require_session_or_api)])


def _actor(request: Request, override: str | None = None) -> str:
    session = session_username(request)
    if session != "unknown":
        return session
    return (override or "api-client")[:120]


def pack_json(pack: ContentPack) -> dict:
    return {
        "id": pack.id,
        "asset_id": pack.asset_id,
        "title": pack.title,
        "hook": pack.hook,
        "status": pack.status,
        "ai_provider": pack.ai_provider,
        "ai_model": pack.ai_model,
        "hashtags": pack.hashtags,
        "highlights": pack.highlights,
        "video_edit_notes": pack.video_edit_notes,
        "compliance_notes": pack.compliance_notes,
        "platform_variants": {
            key: value for key, value in (pack.platform_variants or {}).items()
            if key in PLATFORMS or key == "_review"
        },
        "approved_by": pack.approved_by,
        "approved_at": iso(pack.approved_at),
        "created_at": iso(pack.created_at),
        "posts": [post_json(p) for p in pack.posts if p.platform in PLATFORMS],
    }


def post_json(post: Post) -> dict:
    return {
        "id": post.id,
        "pack_id": post.pack_id,
        "platform": post.platform,
        "title": post.title,
        "text": post.variant_text,
        "video_path": post.video_path,
        "tracking_url": post.tracking_url,
        "status": post.status,
        "publisher": post.publisher,
        "scheduled_at": iso(post.scheduled_at),
        "published_at": iso(post.published_at),
        "external_id": post.external_id,
        "error": post.error,
        "attempts": post.attempts,
        "max_attempts": post.max_attempts,
        "latest_version": max((v.version for v in post.versions), default=None),
        "approved_version": next(
            (v.version for v in reversed(post.versions) if v.is_approved), None
        ),
        "review_note": post.versions[-1].note if post.versions else "",
        "versions": [
            {
                "version": v.version,
                "approved": v.is_approved,
                "note": v.note,
                "created_by": v.created_by,
                "created_at": iso(v.created_at),
                "approved_by": v.approved_by,
                "approved_at": iso(v.approved_at),
                "content_hash": v.content_hash,
            }
            for v in post.versions
        ],
        "publish_tasks": [
            {
                "task_id": t.task_id,
                "status": t.status,
                "adapter": t.adapter,
                "mode": t.mode,
                "external_id": t.external_id,
                "attempts": t.attempts,
                "error": t.error,
                "created_at": iso(t.created_at),
            }
            for t in post.publish_tasks
        ],
    }


@router.get("/system/status")
def system_status(db: Session = Depends(get_db)) -> dict:
    paused = is_paused(db)
    return {
        "ok": True,
        "paused": paused,
        "demo_mode": settings.is_demo,
        "mock_mode": settings.mock_mode,
        "real_publishing": settings.enable_real_publishing,
        "auto_publish": settings.auto_publish,
        "auto_scan": settings.auto_scan_enabled,
        "integrations": settings.integration_status(),
        "warnings": settings.security_warnings(),
        "time": iso(utcnow()),
    }


@router.post("/scan")
def scan(request: Request, db: Session = Depends(get_db)) -> dict:
    actor = _actor(request)
    result = process_new_assets(db)
    audit(db, actor, "manual_scan", "system", "", {"new": result["scan"]["new_assets"]})
    db.commit()
    return {"ok": True, **result}


@router.get("/assets")
def list_assets(
    limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)
) -> dict:
    from app.models import Asset

    rows = db.scalars(select(Asset).order_by(Asset.id.desc()).limit(limit)).all()
    return {
        "items": [
            {
                "id": a.id,
                "filename": a.filename,
                "rel_path": a.rel_path,
                "kind": a.kind,
                "status": a.status,
                "duration": a.duration,
                "width": a.width,
                "height": a.height,
                "created_at": iso(a.created_at),
            }
            for a in rows
        ]
    }


@router.post("/assets/scan")
def scan_assets_only(request: Request, db: Session = Depends(get_db)) -> dict:
    from app.services.ingest import scan_assets

    result = scan_assets(db, trigger="api-scan-only")
    audit(db, _actor(request), "asset_scan_only", "system", "", result)
    db.commit()
    return {"ok": True, **result}


@router.post("/operations/editorial")
def submit_editorial(
    request: Request,
    manifest: str = Form(..., max_length=18000),
    horizontal: UploadFile = File(...),
    vertical: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict:
    if not api_key_valid(request):
        raise HTTPException(401, "需要本机 API Key")
    try:
        edit = EditorialManifest.model_validate_json(manifest)
    except ValidationError as exc:
        raise HTTPException(422, [{"field": error["loc"], "message": error["msg"]} for error in exc.errors()]) from exc
    asset = db.get(Asset, edit.asset_id)
    if not asset:
        raise HTTPException(404, "素材不存在")
    try:
        pack = import_editorial(db, asset, edit, horizontal, vertical, "Codex")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"ok": True, "pack": pack_json(pack), "review_url": f"/workbench/{pack.id}"}


@router.get("/operations/packs/{pack_id}/release")
def editorial_release_preview(pack_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    if not api_key_valid(request):
        raise HTTPException(401, "需要本机 API Key")
    pack = db.get(ContentPack, pack_id)
    if not pack:
        raise HTTPException(404, "内容包不存在")
    rows, revision = release_preview(db, pack)
    return {
        "revision": revision, "blocker": release_blocker(pack), "paused": is_paused(db),
        "posts": [
            {"id": row["post"].id, "platform": row["post"].platform, "status": row["post"].status,
             "mode": row["mode"], "eligible": row["eligible"]}
            for row in rows
        ],
    }


@router.post("/operations/packs/{pack_id}/release")
def editorial_release(
    pack_id: int, body: EditorialReleaseRequest, request: Request, db: Session = Depends(get_db),
) -> dict:
    if not api_key_valid(request):
        raise HTTPException(401, "需要本机 API Key")
    pack = db.get(ContentPack, pack_id)
    if not pack:
        raise HTTPException(404, "内容包不存在")
    try:
        results = approve_and_release(db, pack, "Codex", body.post_ids, body.revision)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"ok": all(result["ok"] for result in results), "pack_id": pack_id, "results": results}


@router.post("/operations/packs/{pack_id}/policy-check")
def record_policy_check(
    pack_id: int, body: EditorialPolicyCheckRequest, request: Request, db: Session = Depends(get_db),
) -> dict:
    if not api_key_valid(request):
        raise HTTPException(401, "需要本机 API Key")
    pack = db.get(ContentPack, pack_id, with_for_update=True)
    if not pack:
        raise HTTPException(404, "内容包不存在")
    rows, revision = release_preview(db, pack)
    if revision != body.revision:
        raise HTTPException(409, "请核对最新成片和发布方式。")
    post = next((row["post"] for row in rows if row["post"].id == body.post_id), None)
    if not post:
        raise HTTPException(404, "渠道帖子不存在")
    publisher = get_publisher(post.platform).publisher
    notes = body.notes.strip()
    if not publisher.is_real or not notes:
        raise HTTPException(400, "请选择真实发布渠道并填写实际核对记录。")
    try:
        fingerprint = release_fingerprint(post, publisher)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    variants = dict(pack.platform_variants or {})
    review = dict(variants.get("_review", {}))
    checks = dict(review.get("policy_checks", {}))
    checks[post.platform] = {"fingerprint": fingerprint, "notes": notes, "checked_at": iso(utcnow())}
    review["policy_checks"] = checks
    variants["_review"] = review
    pack.platform_variants = variants
    audit(db, "Codex", "release_policy_checked", "post", post.id, {"platform": post.platform})
    db.commit()
    return {"ok": True, "platform": post.platform}


@router.post("/assets/{asset_id}/process")
def process_single_asset(
    asset_id: int, request: Request, force: bool = False, db: Session = Depends(get_db)
) -> dict:
    from app.models import Asset

    asset = db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(404, "素材不存在")
    if asset.status == "analyzed" and not force:
        pack = next(iter(asset.packs), None)
        if pack:
            return {"ok": True, "pack": pack_json(pack), "already_processed": True}
    if asset.status in {"new", "failed"} or force:
        asset.status = "new"
        asset.error = None
        db.commit()
    pack = process_asset(db, asset, force=force)
    if not pack:
        raise HTTPException(
            422,
            {
                "error": "内容生成失败，未创建内容包",
                "asset_error": asset.error,
                "asset_id": asset.id,
            },
        )
    return {"ok": True, "pack": pack_json(pack), "already_processed": False}


@router.get("/config/ai")
def get_ai_settings(db: Session = Depends(get_db)) -> dict:
    cfg = get_ai_config(db)
    capability = None
    if cfg.vision_provider in {"ollama", "openai"}:
        try:
            capability = check_model_capability(cfg.vision_provider, cfg.vision_model).to_dict()
        except VisionError as exc:
            capability = {"vision": False, "reason": str(exc)}
    return {
        "config": cfg.to_dict(),
        "vision_capability": capability,
        "ollama_models": list_ollama_models(),
        "allow_content_without_vision": settings.allow_content_without_vision,
    }


@router.post("/config/ai")
def save_ai_settings(body: AIConfigRequest, db: Session = Depends(get_db)) -> dict:
    if body.vision_provider.lower() in {"ollama", "openai"}:
        try:
            cap = check_model_capability(body.vision_provider, body.vision_model)
        except VisionError as exc:
            raise HTTPException(400, str(exc)) from exc
        if not cap.vision:
            raise HTTPException(
                400,
                f"模型不具备视觉能力：{cap.reason}。请选择 qwen2.5vl:3b 或 gpt-4o 等视觉模型。",
            )
    if body.vision_provider.lower() == "mock" and not settings.allow_content_without_vision:
        raise HTTPException(400, "mock 视觉模型不会看图，当前配置禁止使用")
    try:
        cfg = save_ai_config(
            db,
            text_provider=body.text_provider,
            text_model=body.text_model,
            vision_provider=body.vision_provider,
            vision_model=body.vision_model,
            max_frames=body.max_frames,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    audit(db, "api-client", "ai_config_saved", "system", "", cfg.to_dict())
    db.commit()
    return {"ok": True, "config": cfg.to_dict()}


@router.get("/assets/{asset_id}/analysis")
def asset_analysis(asset_id: int, db: Session = Depends(get_db)) -> dict:
    from app.models import Asset

    asset = db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(404, "素材不存在")
    analysis = db.scalar(select(AssetAnalysis).where(AssetAnalysis.asset_id == asset_id))
    artifacts = db.scalars(
        select(MediaArtifact)
        .where(MediaArtifact.asset_id == asset_id)
        .order_by(MediaArtifact.id)
    ).all()
    return {
        "asset": {
            "id": asset.id,
            "filename": asset.filename,
            "kind": asset.kind,
            "status": asset.status,
            "error": asset.error,
            "meta": asset.meta_json,
        },
        "analysis": (
            {
                "provider": analysis.provider,
                "model": analysis.model,
                "vision_capable": analysis.vision_capable,
                "simulated": analysis.simulated,
                "synthetic_asset": analysis.synthetic_asset,
                "status": analysis.status,
                "summary": analysis.summary,
                "visible_elements": analysis.visible_elements,
                "ui_text": analysis.ui_text,
                "actions": analysis.actions,
                "visual_style": analysis.visual_style,
                "highlight_candidates": analysis.highlight_candidates,
                "do_not_claim": analysis.do_not_claim,
                "frames": analysis.frames,
                "error": analysis.error,
            }
            if analysis
            else None
        ),
        "artifacts": [
            {
                "kind": a.kind,
                "platform": a.platform,
                "path": a.path,
                "width": a.width,
                "height": a.height,
            }
            for a in artifacts
        ],
    }


@router.get("/packs")
def list_packs(
    status: str | None = None, limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(ContentPack).order_by(ContentPack.id.desc()).limit(limit)
    if status:
        stmt = stmt.where(ContentPack.status == status)
    rows = db.scalars(stmt).all()
    return {"items": [pack_json(p) for p in rows]}


@router.get("/packs/{pack_id}")
def get_pack(pack_id: int, db: Session = Depends(get_db)) -> dict:
    pack = db.get(ContentPack, pack_id)
    if not pack:
        raise HTTPException(404, "内容包不存在")
    return pack_json(pack)


@router.post("/packs/{pack_id}/approve")
def approve(
    pack_id: int, body: ApproveRequest, request: Request, db: Session = Depends(get_db)
) -> dict:
    actor = _actor(request, body.actor)
    try:
        result = approve_pack(db, pack_id, actor, body.note)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, **result}


@router.post("/packs/{pack_id}/reject")
def reject(
    pack_id: int, body: RejectRequest, request: Request, db: Session = Depends(get_db)
) -> dict:
    actor = _actor(request, body.actor)
    try:
        result = reject_pack(db, pack_id, actor, body.reason)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, **result}


@router.get("/posts")
def list_posts(
    status: str | None = None, platform: str | None = None,
    limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db),
) -> dict:
    stmt = select(Post).where(Post.platform.in_(PLATFORMS)).order_by(Post.id.desc()).limit(limit)
    if status:
        stmt = stmt.where(Post.status == status)
    if platform:
        stmt = stmt.where(Post.platform == platform)
    return {"items": [post_json(p) for p in db.scalars(stmt).all()]}


@router.get("/publishers/status")
def publisher_status(probe: bool = False) -> dict:
    return {
        "mock_mode": settings.mock_mode,
        "real_publishing_enabled": settings.enable_real_publishing,
        "platforms": all_publisher_statuses(probe=probe),
    }


@router.get("/review/queue")
def review_queue_endpoint(
    status: str | None = None,
    platform: str | None = None,
    limit: int = Query(default=100, ge=1, le=300),
    db: Session = Depends(get_db),
) -> dict:
    posts = review_queue(db, status=status, platform=platform, limit=limit)
    items = []
    for post in posts:
        data = post_json(post)
        pack = db.get(ContentPack, post.pack_id)
        data["pack_status"] = pack.status if pack else ""
        data["pack_title"] = pack.title if pack else ""
        items.append(data)
    return {"items": items, "stats": review_stats(db)}


@router.get("/posts/{post_id}/versions")
def post_versions(post_id: int, db: Session = Depends(get_db)) -> dict:
    post = db.get(Post, post_id)
    if not post or post.platform not in PLATFORMS:
        raise HTTPException(404, "帖子不存在")
    return {
        "post_id": post.id,
        "current_status": post.status,
        "versions": [
            {
                "version": v.version,
                "title": v.title,
                "text": v.text,
                "scheduled_at": iso(v.scheduled_at),
                "content_hash": v.content_hash,
                "is_approved": v.is_approved,
                "approved_by": v.approved_by,
                "approved_at": iso(v.approved_at),
                "note": v.note,
                "created_by": v.created_by,
                "created_at": iso(v.created_at),
            }
            for v in post.versions
        ],
    }


@router.post("/posts/{post_id}/approve")
def approve_post_endpoint(
    post_id: int, body: ApproveRequest, request: Request, db: Session = Depends(get_db)
) -> dict:
    try:
        version = approve_post(db, post_id, _actor(request, body.actor), body.note)
    except (ReviewError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return {
        "ok": True,
        "post_id": post_id,
        "version": version.version,
        "content_hash": version.content_hash,
        "status": "approved",
    }


@router.post("/posts/{post_id}/reject")
def reject_post_endpoint(
    post_id: int, body: RejectRequest, request: Request, db: Session = Depends(get_db)
) -> dict:
    try:
        post = reject_post(db, post_id, _actor(request, body.actor), body.reason)
    except (ReviewError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "post_id": post.id, "status": post.status}


@router.post("/posts/{post_id}/edit")
def edit_post_endpoint(
    post_id: int, body: PostEditRequest, request: Request, db: Session = Depends(get_db)
) -> dict:
    try:
        version = edit_post(
            db, post_id, _actor(request, body.actor),
            title=body.title, text=body.text,
            scheduled_at=body.scheduled_at, note=body.note,
        )
    except (ReviewError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return {
        "ok": True, "post_id": post_id, "version": version.version,
        "status": "pending_approval", "note": "修改后需重新批准",
    }


@router.post("/posts/{post_id}/regenerate")
def regenerate_post_endpoint(
    post_id: int, body: ApproveRequest, request: Request, db: Session = Depends(get_db)
) -> dict:
    try:
        pack = regenerate_post(db, post_id, _actor(request, body.actor), body.note)
    except (ReviewError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    if not pack:
        raise HTTPException(422, "重新生成失败，请查看素材错误")
    return {"ok": True, "old_post_id": post_id, "new_pack_id": pack.id, "status": pack.status}


@router.get("/publish/tasks")
def list_publish_tasks(
    status: str | None = None,
    limit: int = Query(default=100, ge=1, le=300),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(PublishTask).where(PublishTask.platform.in_(PLATFORMS)).order_by(PublishTask.id.desc()).limit(limit)
    if status:
        stmt = stmt.where(PublishTask.status == status)
    return {
        "items": [
            {
                "task_id": t.task_id,
                "post_id": t.post_id,
                "version_id": t.version_id,
                "platform": t.platform,
                "adapter": t.adapter,
                "mode": t.mode,
                "status": t.status,
                "idempotency_key": t.idempotency_key,
                "external_id": t.external_id,
                "attempts": t.attempts,
                "error": t.error,
                "created_at": iso(t.created_at),
                "finished_at": iso(t.finished_at),
            }
            for t in db.scalars(stmt).all()
        ]
    }


@router.get("/publish/tasks/{task_id}")
def get_publish_task(task_id: str, db: Session = Depends(get_db)) -> dict:
    task = db.scalar(select(PublishTask).where(PublishTask.task_id == task_id))
    if not task or task.platform not in PLATFORMS:
        raise HTTPException(404, "发布任务不存在")
    return {
        "task_id": task.task_id,
        "post_id": task.post_id,
        "version_id": task.version_id,
        "platform": task.platform,
        "adapter": task.adapter,
        "mode": task.mode,
        "status": task.status,
        "external_id": task.external_id,
        "attempts": task.attempts,
        "error": task.error,
        "request": task.request_json,
        "response": task.response_json,
    }


@router.post("/publish/tasks/{task_id}/query")
def query_task_status(
    task_id: str, request: Request, db: Session = Depends(get_db)
) -> dict:
    return query_publish_status(db, task_id, _actor(request))


@router.post("/posts/{post_id}/publish-now")
def post_publish_now(
    post_id: int, body: PublishNowRequest, request: Request, db: Session = Depends(get_db)
) -> dict:
    result = publish_now(db, post_id, _actor(request, body.actor))
    return result


@router.post("/publish/due")
def publish_due_endpoint(request: Request, db: Session = Depends(get_db)) -> dict:
    return publish_due(db, _actor(request))


@router.post("/system/pause")
def pause_endpoint(
    body: PauseRequest, request: Request, db: Session = Depends(get_db)
) -> dict:
    actor = _actor(request, body.actor)
    pause(db, body.paused, actor, body.reason)
    return {"ok": True, "paused": body.paused}


@router.post("/scheduler/tick")
def scheduler_tick(
    request: Request,
    force_scan: bool = False,
    force_publish: bool = False,
    db: Session = Depends(get_db),
) -> dict:
    return tick(db, force_scan=force_scan, force_publish=force_publish)


@router.post("/steam/import")
async def steam_import(
    request: Request,
    file: UploadFile | None = File(default=None),
    path: str | None = Form(default=None),
    game_id: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> dict:
    actor = _actor(request)
    try:
        if file is not None:
            raw = await file.read()
            if len(raw) > 20 * 1024 * 1024:
                raise HTTPException(413, "CSV 超过 20MB")
            return import_csv_bytes(
                db, raw, file.filename or "upload.csv", actor,
                game_id=game_id or None,
            )
        if path:
            if ".." in path:
                raise HTTPException(400, "非法路径")
            return import_csv_path(
                db, settings.steam_csv_path / path, actor, game_id=game_id or None
            )
        raise HTTPException(400, "请上传 CSV 文件或提供 steam_csv 目录内的相对路径")
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/steam/import-directory")
def steam_import_directory(request: Request, db: Session = Depends(get_db)) -> dict:
    try:
        result = import_directory(db, settings.steam_csv_path, _actor(request))
        audit(db, _actor(request), "steam_csv_directory_import", "steam_metrics", "", result)
        db.commit()
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/social/import")
async def social_import(
    request: Request,
    file: UploadFile | None = File(default=None),
    path: str | None = Form(default=None),
    game_id: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> dict:
    actor = _actor(request)
    try:
        if file is not None:
            raw = await file.read()
            if len(raw) > 20 * 1024 * 1024:
                raise HTTPException(413, "CSV 超过 20MB")
            return import_social_bytes(
                db, raw, file.filename or "social.csv", actor,
                game_id=game_id or None,
            )
        if path:
            if ".." in path:
                raise HTTPException(400, "非法路径")
            return import_social_path(db, settings.social_csv_path / path, actor)
        raise HTTPException(400, "请上传社交媒体 CSV 或提供 social_csv 目录内的相对路径")
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/social/import-directory")
def social_import_directory(request: Request, db: Session = Depends(get_db)) -> dict:
    result = import_social_directory(db, settings.social_csv_path, _actor(request))
    audit(db, _actor(request), "social_csv_directory_import", "social_metrics", "", result)
    db.commit()
    return result


@router.post("/social/import-demo")
def social_import_demo(request: Request, db: Session = Depends(get_db)) -> dict:
    result = import_social_bytes(
        db, demo_social_csv().encode("utf-8"), "demo_social.csv", _actor(request)
    )
    audit(db, _actor(request), "social_demo_import", "social_metrics", "", result)
    db.commit()
    return result


@router.get("/analytics/summary")
def analytics(
    days: int = Query(default=28, ge=1, le=365),
    game_id: str | None = None,
    platform: str | None = None,
    content: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
) -> dict:
    return analytics_summary(
        db, days, game_id=game_id, platform=platform, content=content,
        start_date=start_date, end_date=end_date,
    )


@router.get("/analytics/insights")
def analytics_insights(
    days: int = Query(default=28, ge=1, le=365),
    game_id: str | None = None,
    platform: str | None = None,
    content: str | None = None,
    use_ai: bool = False,
    db: Session = Depends(get_db),
) -> dict:
    if use_ai:
        return generate_ai_insights(db, days, game_id, platform, content)
    from app.services.insights import generate_insights

    summary = analytics_summary(
        db, days, game_id=game_id, platform=platform, content=content
    )
    return {"metrics": summary, "insights": generate_insights(summary, use_ai=False)}


@router.get("/games")
def games(db: Session = Depends(get_db)) -> dict:
    ensure_default_game(db)
    db.commit()
    return {
        "items": [
            {"game_id": g.game_id, "name": g.name,
             "steam_app_id": g.steam_app_id, "store_url": g.store_url}
            for g in list_games(db)
        ]
    }


@router.get("/tracking/url")
def tracking_url(
    platform: str,
    content_id: str,
    game_id: str | None = None,
    campaign: str | None = None,
    store_url: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    game = ensure_default_game(db)
    db.commit()
    if game_id and game_id != game.game_id:
        from app.models import Game

        game = db.scalar(select(Game).where(Game.game_id == game_id))
        if not game:
            raise HTTPException(404, "游戏不存在")
    try:
        url = build_tracking_url(
            store_url=store_url or game.store_url,
            game_id=game.game_id,
            platform=platform,
            content_id=content_id,
            campaign=campaign,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "game_id": game.game_id, "steam_app_id": game.steam_app_id, "url": url}


@router.get("/tracking/links")
def tracking_links(pack_id: int, db: Session = Depends(get_db)) -> dict:
    from app.models import ContentPack

    pack = db.get(ContentPack, pack_id)
    if not pack:
        raise HTTPException(404, "内容包不存在")
    game = ensure_default_game(db)
    db.commit()
    links = links_for_pack(game.store_url, game.game_id, pack.id, asset_kind="")
    return {"ok": True, "pack_id": pack.id, "game_id": game.game_id,
            "steam_app_id": game.steam_app_id, "links": links}


@router.post("/reports/daily")
def daily_report(
    request: Request,
    game_id: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    report = generate_daily_report(db, game_id=game_id or None)
    audit(db, _actor(request), "manual_daily_report", "report", report.id, {})
    db.commit()
    return {
        "ok": True,
        "id": report.id,
        "day": report.day.isoformat(),
        "insights": report.insights,
        "provider": report.provider,
        "markdown_file": f"data/outputs/reports/daily_{report.day.isoformat()}.md",
    }


@router.post("/reports/weekly")
def weekly_report(
    body: ReportRequest, request: Request, db: Session = Depends(get_db)
) -> dict:
    actor = _actor(request, body.actor)
    report = generate_weekly_report(db, body.week_start, game_id=None)
    audit(db, actor, "manual_weekly_report", "report", report.id, {})
    db.commit()
    return {
        "ok": True,
        "id": report.id,
        "week_start": report.week_start.isoformat(),
        "week_end": report.week_end.isoformat(),
        "strategy": report.strategy,
        "markdown_file": f"data/outputs/reports/weekly_{report.week_start.isoformat()}.md",
    }


@router.get("/reports/latest")
def latest_report(db: Session = Depends(get_db)) -> dict:
    report = db.scalar(select(WeeklyReport).order_by(WeeklyReport.week_start.desc()))
    if not report:
        raise HTTPException(404, "还没有周报")
    return {
        "id": report.id,
        "week_start": report.week_start.isoformat(),
        "week_end": report.week_end.isoformat(),
        "summary": report.summary,
        "strategy": report.strategy,
        "provider": report.provider,
        "created_at": iso(report.created_at),
    }


@router.post("/feedback")
def create_feedback(body: FeedbackRequest, db: Session = Depends(get_db)) -> dict:
    category = body.category if body.category in FEEDBACK_CATEGORIES else "other"
    existing = db.scalar(
        select(Feedback).where(
            Feedback.source == body.source[:40],
            Feedback.external_id == body.external_id[:160],
        )
    ) if body.external_id else None
    if existing:
        return {"ok": True, "id": existing.id, "deduplicated": True}
    row = Feedback(
        source=body.source[:40],
        external_id=body.external_id[:160],
        category=category,
        author_hash=hash_author(body.author_id) if body.author_id else "",
        message=body.message[:4000],
        status="open",
    )
    db.add(row)
    db.flush()
    audit(db, "bot", "feedback_created", "feedback", row.id, {"category": category})
    db.commit()
    return {"ok": True, "id": row.id, "deduplicated": False}


@router.get("/feedback")
def list_feedback(
    status: str | None = None, limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(Feedback).order_by(Feedback.id.desc()).limit(limit)
    if status:
        stmt = stmt.where(Feedback.status == status)
    items = []
    for f in db.scalars(stmt).all():
        detail = db.scalar(
            select(FeedbackDetail).where(FeedbackDetail.feedback_id == f.id)
        )
        items.append(
            {
                "id": f.id,
                "source": f.source,
                "category": f.category,
                "message": f.message,
                "status": f.status,
                "kind": detail.kind if detail else "",
                "severity": detail.severity if detail else "",
                "priority": detail.priority if detail else "",
                "game_version": detail.game_version if detail else "",
                "created_at": iso(f.created_at),
            }
        )
    return {"items": items}


@router.post("/feedback/{feedback_id}/status")
def update_feedback_status(
    feedback_id: int, body: FeedbackStatusRequest, request: Request,
    db: Session = Depends(get_db),
) -> dict:
    row = db.get(Feedback, feedback_id)
    if not row:
        raise HTTPException(404, "反馈不存在")
    row.status = body.status
    audit(db, _actor(request, body.actor), "feedback_status", "feedback", row.id, {"status": row.status})
    db.commit()
    return {"ok": True, "id": row.id, "status": row.status}


@router.post("/discord/report")
def discord_report(body: DiscordReportRequest, db: Session = Depends(get_db)) -> dict:
    if not body.summary.strip() and not body.actual.strip():
        raise HTTPException(400, "报告内容为空")
    return create_report(
        db,
        source=body.source,
        external_id=body.external_id,
        kind=body.kind,
        summary=body.summary,
        author_id=body.author_id,
        severity=body.severity,
        game_version=body.game_version,
        platform=body.platform,
        steps=body.steps,
        expected=body.expected,
        actual=body.actual,
        extra=body.extra,
    )


@router.get("/discord/settings")
def get_discord_settings(db: Session = Depends(get_db)) -> dict:
    return {"ok": True, **discord_settings(db)}


@router.post("/discord/pause")
def discord_pause(
    body: DiscordPauseRequest, request: Request, db: Session = Depends(get_db)
) -> dict:
    actor = _actor(request, body.actor)
    return {"ok": True, **set_discord_paused(db, body.paused, actor, body.reason)}


@router.post("/discord/summary")
def discord_daily_summary(
    body: DiscordSummaryRequest, request: Request, db: Session = Depends(get_db)
) -> dict:
    result = daily_summary(db, body.day)
    audit(db, _actor(request), "discord_daily_summary", "feedback", "", {"date": result["date"]})
    db.commit()
    return {"ok": True, **result}


@router.get("/audit")
def audit_log(
    limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)
) -> dict:
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)).all()
    return {
        "items": [
            {
                "id": r.id,
                "actor": r.actor,
                "action": r.action,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "detail": r.detail,
                "created_at": iso(r.created_at),
            }
            for r in rows
        ]
    }
