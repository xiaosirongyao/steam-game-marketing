from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import PROJECT_ROOT, settings
from app.constants import PLATFORM_LABELS, PLATFORMS
from app.db import get_db
from app.models import (
    Asset,
    AssetAnalysis,
    AuditLog,
    ContentPack,
    Feedback,
    FeedbackDetail,
    MediaArtifact,
    Post,
    DailyReport,
    SteamMetric,
    WeeklyReport,
)
from app.security import (
    CSRF_FIELD,
    SESSION_COOKIE,
    cookie_secure,
    csrf_for,
    login_throttle,
    read_session,
    session_username,
    sign_session,
    verify_csrf,
    verify_password,
)
from app.services.ai_config import get_ai_config, save_ai_config
from app.services.games import ensure_default_game, list_games
from app.services.tracking import build_tracking_url as make_tracking_url
from app.services.ingest import classify, scan_assets
from app.services.analytics import (
    analytics_summary,
    generate_ai_insights,
    generate_daily_report,
    generate_weekly_report,
)
from app.services.media import MediaError, ffmpeg_available
from app.services.operations import (
    accept_source, approve_and_release, process_one, release_blocker, release_preview,
)
from app.services.publishers import all_publisher_statuses
from app.services.pipeline import process_new_assets
from app.services.scheduler import tick
from app.services.state import get_state, is_paused, pause
from app.services.social_import import demo_social_csv, import_social_bytes
from app.services.steam_import import demo_csv_text, import_csv_bytes
from app.services.vision import VisionError, check_model_capability, list_ollama_models
from app.utils import iso, utcnow

class CompatTemplates(Jinja2Templates):
    """Support both the legacy (name, context) and current (request, name, context) APIs."""

    def TemplateResponse(self, *args, **kwargs):  # type: ignore[override]
        if args and isinstance(args[0], str):
            name = args[0]
            ctx = args[1] if len(args) > 1 else kwargs.pop("context", {})
            request = ctx.get("request")
            try:
                return super().TemplateResponse(request=request, name=name, context=ctx)
            except TypeError:
                return super().TemplateResponse(name, ctx)
        return super().TemplateResponse(*args, **kwargs)


router = APIRouter(include_in_schema=False)
templates = CompatTemplates(directory=str(PROJECT_ROOT / "app" / "templates"))


def _media_url(value: str | None) -> str:
    if not value:
        return ""
    text = value.replace("\\", "/")
    for prefix in ("data/outputs/", "./data/outputs/"):
        if text.startswith(prefix):
            return "/media/" + text[len(prefix):]
    candidate = Path(text)
    if candidate.is_absolute() and candidate.is_relative_to(settings.outputs_path):
        return "/media/" + candidate.relative_to(settings.outputs_path).as_posix()
    return "/media/" + text.lstrip("/")


def _pct_of(value: float, maximum: float) -> float:
    return round((value / maximum) * 100, 1) if maximum else 0.0


templates.env.filters["media_url"] = _media_url
templates.env.globals["pct_of"] = _pct_of


def english_notice(msg):
    import re
    values=re.findall(r"\d+",msg)
    if "新增" in msg and "更新" in msg and len(values)>=3:
        return f"Imported {values[0]}, updated {values[1]}, skipped {values[2]}."
    return next((v for k,v in [("成片已就绪","Cuts ready."),("已上传","Files uploaded."),("日报","Daily report generated."),("周报","Weekly report generated."),("已提交","Check the local exports."),("模型配置","Model preferences saved."),("扫描完成","Scan complete.")] if k in msg),"Done.")

def context(request: Request, db: Session, **kwargs) -> dict:
    session = read_session(request)
    from app.routers.connect import connection
    lang = "en" if request.cookies.get("studio_lang",settings.language)=="en" else "zh"
    base = {
        "lang": lang, "T": lambda zh,en: en if lang=="en" else zh,
        "channels": connection(request).get("channels",[]),
        "mode": get_ai_config(db).vision_provider,
        "request": request,
        "settings": settings,
        "publishing_platforms": PLATFORMS,
        "csrf": csrf_for(request),
        "username": (session or {}).get("u", ""),
        "paused": is_paused(db),
        "pause_reason": get_state(db, "pause_reason", ""),
        "ffmpeg_ok": ffmpeg_available(),
        "msg": request.query_params.get("msg", ""),
        "err": request.query_params.get("err", ""),
        "today": date.today().isoformat(),
    }
    base.update(kwargs)
    return base


def _guard_csrf(request: Request, token: str | None) -> None:
    if not verify_csrf(request, token):
        raise HTTPException(status_code=403, detail="CSRF 校验失败，请刷新页面后重试")


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url=url, status_code=303)


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, db: Session = Depends(get_db)):
    if read_session(request):
        return _redirect("/")
    return templates.TemplateResponse(
        "login.html",
        context(request, db, title="登录"),
    )


@router.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    if settings.desktop_auth: return _redirect("/login")
    client = request.client.host if request.client else "unknown"
    if login_throttle.blocked(client):
        return _redirect("/login?err=尝试次数过多，请 10 分钟后重试")
    if username != settings.admin_username or not verify_password(password, settings.admin_password):
        login_throttle.fail(client)
        return _redirect("/login?err=用户名或密码错误")
    login_throttle.reset(client)
    token, _csrf = sign_session(username)
    resp = _redirect("/?msg=登录成功")
    resp.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_ttl_minutes * 60,
        httponly=True,
        samesite="lax",
        secure=cookie_secure(),
        path="/",
    )
    return resp


@router.post("/logout")
def logout(request: Request, csrf_token: str = Form(default=""), db: Session = Depends(get_db)):
    _guard_csrf(request, csrf_token)
    from app.routers.connect import disconnect
    disconnect(request)
    resp = _redirect("/login?msg=已退出")
    resp.delete_cookie(SESSION_COOKIE, path="/")
    return resp


@router.get("/", response_class=HTMLResponse)
def workbench(request: Request, db: Session = Depends(get_db)):
    packs = db.scalars(select(ContentPack).order_by(ContentPack.id.desc()).limit(12)).all()
    sources = db.scalars(select(Asset).where(Asset.kind == "video").order_by(Asset.id.desc()).limit(20)).all()
    return templates.TemplateResponse(
        "workbench.html", context(request, db, title="运营工作台", packs=packs, sources=sources),
    )


def _workbench_feedback(path: str, key: str, message: str) -> RedirectResponse:
    return _redirect(f"{path}?{urlencode({key: message})}")


@router.post("/workbench/process")
def workbench_process(
    request: Request,
    csrf_token: str = Form(default=""),
    asset_id: int | None = Form(default=None),
    regenerate: bool = Form(default=False),
    video: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
):
    _guard_csrf(request, csrf_token)
    try:
        if video and video.filename:
            asset = accept_source(db, video)
        else:
            asset = db.get(Asset, asset_id) if asset_id else None
        if not asset or asset.kind != "video":
            raise ValueError("请选择已入库的视频，或上传一个视频。")
        pack = process_one(db, asset, force=regenerate)
        if pack is None:
            raise ValueError(asset.error or "处理失败，请重试该素材。")
    except ValueError as exc:
        return _workbench_feedback("/", "err", str(exc))
    except (OSError, MediaError):
        return _workbench_feedback("/", "err", "视频处理失败，请检查本地磁盘或 FFmpeg 后重试。")
    return _workbench_feedback(f"/workbench/{pack.id}", "msg", "成片已就绪。")


@router.get("/workbench/{pack_id}", response_class=HTMLResponse)
def workbench_review(pack_id: int, request: Request, db: Session = Depends(get_db)):
    pack = db.get(ContentPack, pack_id)
    if not pack:
        raise HTTPException(404, "内容包不存在")
    replacement = (pack.platform_variants or {}).get("_review", {}).get("replaced_by")
    if replacement:
        return _redirect(f"/workbench/{replacement}")
    rows, revision = release_preview(db, pack)
    cuts = {}
    for row in rows:
        post = row["post"]
        if post.video_path:
            orientation = "竖版" if post.platform in {"youtube_shorts", "tiktok"} else "横版"
            cuts[orientation] = post.video_path
    return templates.TemplateResponse(
        "workbench_review.html", context(
            request, db, title=f"看片 #{pack.id}", pack=pack, rows=rows, cuts=cuts, labels=PLATFORM_LABELS,
            revision=revision, blocker=release_blocker(pack),
        ),
    )


@router.post("/workbench/{pack_id}/release")
def workbench_release(
    pack_id: int, request: Request, csrf_token: str = Form(default=""),
    revision: str = Form(default=""), db: Session = Depends(get_db),
):
    _guard_csrf(request, csrf_token)
    pack = db.get(ContentPack, pack_id)
    if not pack:
        raise HTTPException(404, "内容包不存在")
    path = f"/workbench/{pack_id}"
    rows, _ = release_preview(db, pack)
    try:
        results = approve_and_release(db, pack, session_username(request),
            {row["post"].id for row in rows}, revision,
            confirmation_note="用户在看片页点击同意并发布")
    except ValueError as exc:
        return _workbench_feedback(path, "err", str(exc))
    failures = [result.get("reason") or result.get("detail") or "执行失败"
                for result in results if not result["ok"]]
    if failures:
        return _workbench_feedback(path, "err", "；".join(failures))
    return _workbench_feedback(path, "msg", "已完成模拟发布。" if settings.mock_mode else "已提交，请查看各渠道的处理结果。")


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    summary = analytics_summary(db, 7)
    counts = {
        "assets": db.scalar(select(func.count(Asset.id))) or 0,
        "packs": db.scalar(select(func.count(ContentPack.id))) or 0,
        "pending": db.scalar(
            select(func.count(ContentPack.id)).where(
                ContentPack.status.in_(("pending", "pending_review"))
            )
        ) or 0,
        "published_posts": db.scalar(
            select(func.count(Post.id)).where(Post.platform.in_(PLATFORMS), Post.status == "published")
        ) or 0,
        "failed_posts": db.scalar(
            select(func.count(Post.id)).where(Post.platform.in_(PLATFORMS), Post.status == "failed")
        ) or 0,
        "feedback_open": db.scalar(
            select(func.count(Feedback.id)).where(Feedback.status == "open")
        ) or 0,
    }
    recent_packs = db.scalars(
        select(ContentPack).order_by(ContentPack.id.desc()).limit(6)
    ).all()
    recent_posts = db.scalars(select(Post).where(Post.platform.in_(PLATFORMS)).order_by(Post.id.desc()).limit(8)).all()
    warnings = settings.security_warnings()
    return templates.TemplateResponse(
        "dashboard.html",
        context(
            request, db, title="总览", summary=summary, counts=counts,
            recent_packs=recent_packs, recent_posts=recent_posts, warnings=warnings,
        ),
    )


@router.post("/scan")
def scan(request: Request, csrf_token: str = Form(default=""), db: Session = Depends(get_db)):
    _guard_csrf(request, csrf_token)
    try:
        result = process_new_assets(db)
        msg = (
            f"扫描完成：新增素材 {result['scan']['new_assets']}，"
            f"生成内容包 {len(result['generated_packs'])} 个，"
            f"失败 {len(result['failed_assets'])} 个"
        )
        return _redirect(f"/?msg={msg}")
    except Exception as exc:  # noqa: BLE001
        return _redirect(f"/?err=扫描失败：{type(exc).__name__}")


@router.get("/assets", response_class=HTMLResponse)
def assets_page(request: Request, db: Session = Depends(get_db)):
    rows = db.scalars(select(Asset).order_by(Asset.id.desc()).limit(200)).all()
    return templates.TemplateResponse(
        "assets.html", context(request, db, title="素材库", assets=rows)
    )


@router.post("/assets/upload")
async def upload_assets(
    request: Request,
    csrf_token: str = Form(default=""),
    auto_generate: str = Form(default="1"),
    files: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
):
    _guard_csrf(request, csrf_token)
    settings.ensure_dirs()
    saved = []
    errors = []
    stamp = utcnow().strftime("%Y%m%d_%H%M%S")
    for upload in files:
        original = Path((upload.filename or "asset").replace(chr(92), "/")).name
        if ":" in original or original.startswith(".") or classify(Path(original)) is None:
            errors.append(f"{original}: 不支持的文件类型")
            continue
        target = settings.assets_path / original
        if target.exists():
            target = settings.assets_path / f"{Path(original).stem}-{stamp}{Path(original).suffix}"
        size = 0
        try:
            from uuid import uuid4
            if target.exists(): target = target.with_stem(uuid4().hex)
            with target.open("xb") as out:
                while True:
                    chunk = await upload.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > 2 * 1024 * 1024 * 1024:
                        raise ValueError("文件超过 2GB")
                    out.write(chunk)
            saved.append(target.name)
        except Exception as exc:  # noqa: BLE001
            target.unlink(missing_ok=True)
            errors.append(f"{original}: {type(exc).__name__}")
    if not saved:
        detail = "；".join(errors[:3]) if errors else ""
        return _redirect("/assets?err=没有成功上传任何文件" + ("：" + detail if detail else ""))

    if auto_generate == "1":
        result = process_new_assets(db)
        message = f"已上传 {len(saved)} 个文件，新增内容包 {len(result['generated_packs'])} 个"
        if result["failed_assets"]:
            message += f"，失败素材 {len(result['failed_assets'])} 个（请查看素材详情）"
    else:
        scan_assets(db, trigger="upload")
        message = f"已上传 {len(saved)} 个文件，已入库等待处理"
    if errors:
        message += "；部分失败：" + "；".join(errors[:3])
    return _redirect(f"/assets?msg={message}")


@router.get("/assets/{asset_id}", response_class=HTMLResponse)
def asset_page(asset_id: int, request: Request, db: Session = Depends(get_db)):
    asset = db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(404, "素材不存在")
    analysis = db.scalar(select(AssetAnalysis).where(AssetAnalysis.asset_id == asset.id))
    artifacts = db.scalars(
        select(MediaArtifact)
        .where(MediaArtifact.asset_id == asset.id)
        .order_by(MediaArtifact.id.desc())
    ).all()
    packs = db.scalars(
        select(ContentPack).where(ContentPack.asset_id == asset.id).order_by(ContentPack.id.desc())
    ).all()
    return templates.TemplateResponse(
        "asset_detail.html",
        context(
            request, db, title=f"素材 #{asset.id}", asset=asset,
            analysis=analysis, artifacts=artifacts, packs=packs,
        ),
    )


@router.get("/packs")
@router.get("/review")
def legacy_review_page():
    return _redirect("/")


@router.get("/packs/{pack_id}")
def legacy_pack_page(pack_id: int):
    return _redirect(f"/workbench/{pack_id}")


@router.get("/posts", response_class=HTMLResponse)
def posts_page(
    request: Request, status: str | None = None, platform: str | None = None,
    db: Session = Depends(get_db),
):
    stmt = select(Post).where(Post.platform.in_(PLATFORMS)).order_by(Post.id.desc()).limit(200)
    if status:
        stmt = stmt.where(Post.status == status)
    if platform:
        stmt = stmt.where(Post.platform == platform)
    rows = db.scalars(stmt).all()
    return templates.TemplateResponse(
        "posts.html",
        context(request, db, title="发布任务", posts=rows, status=status or "", platform=platform or ""),
    )


@router.post("/system/pause")
def pause_web(
    request: Request, csrf_token: str = Form(default=""),
    paused: str = Form(default="1"), reason: str = Form(default=""),
    db: Session = Depends(get_db),
):
    _guard_csrf(request, csrf_token)
    pause(db, paused == "1", session_username(request), reason)
    return _redirect("/?msg=系统暂停状态已更新")


@router.post("/scheduler/tick")
def scheduler_tick_web(
    request: Request, csrf_token: str = Form(default=""),
    db: Session = Depends(get_db),
):
    _guard_csrf(request, csrf_token)
    result = tick(db, force_scan=True, force_publish=False)
    return _redirect(f"/?msg=调度完成：{result}")


@router.get("/analytics", response_class=HTMLResponse)
def analytics_page(
    request: Request, days: int = Query(default=28, ge=1, le=365),
    game_id: str | None = None, platform: str | None = None, content: str | None = None,
    start_date: date | None = None, end_date: date | None = None,
    ai: int = 0, db: Session = Depends(get_db),
):
    summary = analytics_summary(
        db, days, game_id=game_id, platform=platform, content=content,
        start_date=start_date, end_date=end_date,
    )
    ai_insights = None
    if ai:
        ai_insights = generate_ai_insights(db, days, game_id, platform, content)
    latest = db.scalar(select(WeeklyReport).order_by(WeeklyReport.week_start.desc()))
    latest_daily = db.scalar(select(DailyReport).order_by(DailyReport.day.desc()))
    csv_files = sorted(settings.steam_csv_path.glob("*.csv"), reverse=True)[:5] if settings.steam_csv_path.exists() else []
    social_files = sorted(settings.social_csv_path.glob("*.csv"), reverse=True)[:5] if settings.social_csv_path.exists() else []
    max_visits = max((d["visits"] for d in summary["daily"]), default=0)
    max_wl = max((s["wishlists"] for s in summary["by_source"]), default=0)
    max_impressions = max((s.get("impressions") or 0 for s in summary["by_platform"]), default=0)
    return templates.TemplateResponse(
        "analytics.html",
        context(
            request, db, title="营销分析", summary=summary, days=days,
            ai_insights=ai_insights, latest=latest, latest_daily=latest_daily, csv_files=csv_files,
            social_files=social_files, max_visits=max_visits, max_wl=max_wl,
            max_impressions=max_impressions,
            game_id=game_id or "", platform=platform or "", content=content or "",
        ),
    )


@router.get("/tracking", response_class=HTMLResponse)
def tracking_page(
    request: Request,
    platform: str = "x",
    content_id: str = "",
    game_id: str = "",
    campaign: str = "",
    db: Session = Depends(get_db),
):
    ensure_default_game(db)
    db.commit()
    games = list_games(db)
    url = ""
    error = ""
    try:
        game = next((g for g in games if g.game_id == game_id), games[0] if games else None)
        if game and platform and content_id:
            url = make_tracking_url(
                store_url=game.store_url,
                game_id=game.game_id,
                platform=platform,
                content_id=content_id,
                campaign=campaign or None,
            )
    except ValueError as exc:
        error = str(exc)
    return templates.TemplateResponse(
        "tracking.html",
        context(
            request, db, title="UTM 追踪链接", games=games, url=url, error=error,
            platform=platform, content_id=content_id, game_id=game_id, campaign=campaign,
        ),
    )


@router.post("/steam/import")
async def steam_import_web(
    request: Request, csrf_token: str = Form(default=""),
    game_id: str = Form(default=""),
    file: UploadFile | None = File(default=None), db: Session = Depends(get_db),
):
    _guard_csrf(request, csrf_token)
    if file is None:
        return _redirect("/analytics?err=请选择 CSV 文件")
    raw = await file.read()
    if len(raw) > 20 * 1024 * 1024:
        return _redirect("/analytics?err=CSV 超过 20MB")
    try:
        result = import_csv_bytes(
            db, raw, file.filename or "upload.csv", session_username(request),
            game_id=game_id or None,
        )
        return _redirect(
            f"/analytics?msg=导入完成：新增 {result['imported']}，更新 {result['updated']}，跳过 {result['skipped']}"
        )
    except ValueError as exc:
        return _redirect(f"/analytics?err={exc}")


@router.post("/steam/import-demo")
def steam_import_demo_web(
    request: Request, csrf_token: str = Form(default=""), db: Session = Depends(get_db),
):
    _guard_csrf(request, csrf_token)
    result = import_csv_bytes(
        db, demo_csv_text().encode("utf-8"), "demo_steam_utm.csv", session_username(request)
    )
    return _redirect(
        f"/analytics?msg=演示数据已载入：新增 {result['imported']}，更新 {result['updated']}"
    )


@router.post("/social/import")
async def social_import_web(
    request: Request, csrf_token: str = Form(default=""),
    game_id: str = Form(default=""),
    file: UploadFile | None = File(default=None), db: Session = Depends(get_db),
):
    _guard_csrf(request, csrf_token)
    if file is None:
        return _redirect("/analytics?err=请选择社交媒体 CSV 文件")
    raw = await file.read()
    if len(raw) > 20 * 1024 * 1024:
        return _redirect("/analytics?err=CSV 超过 20MB")
    try:
        result = import_social_bytes(
            db, raw, file.filename or "social.csv", session_username(request),
            game_id=game_id or None,
        )
        return _redirect(
            f"/analytics?msg=社交数据导入：新增 {result['imported']}，"
            f"更新 {result['updated']}，跳过 {result['skipped']}"
        )
    except ValueError as exc:
        return _redirect(f"/analytics?err={exc}")


@router.post("/social/import-demo")
def social_import_demo_web(
    request: Request, csrf_token: str = Form(default=""),
    game_id: str = Form(default=""), db: Session = Depends(get_db),
):
    _guard_csrf(request, csrf_token)
    result = import_social_bytes(
        db, demo_social_csv().encode("utf-8"), "demo_social.csv",
        session_username(request), game_id=game_id or None,
    )
    return _redirect(
        f"/analytics?msg=社交演示数据已载入：新增 {result['imported']}，更新 {result['updated']}"
    )


@router.post("/reports/daily")
def daily_web(
    request: Request, csrf_token: str = Form(default=""),
    game_id: str = Form(default=""), db: Session = Depends(get_db),
):
    _guard_csrf(request, csrf_token)
    report = generate_daily_report(db, game_id=game_id or None,language=request.cookies.get("studio_lang",settings.language))
    return _redirect(f"/analytics?msg=日报已生成（{report.day}）")


@router.post("/reports/weekly")
def weekly_web(
    request: Request, csrf_token: str = Form(default=""),
    db: Session = Depends(get_db),
):
    _guard_csrf(request, csrf_token)
    report = generate_weekly_report(db,language=request.cookies.get("studio_lang",settings.language))
    return _redirect(f"/analytics?msg=周报已生成（{report.week_start} → {report.week_end}）")


@router.get("/feedback", response_class=HTMLResponse)
def feedback_page(
    request: Request, status: str | None = None, db: Session = Depends(get_db)
):
    stmt = select(Feedback).order_by(Feedback.id.desc()).limit(200)
    if status:
        stmt = stmt.where(Feedback.status == status)
    rows = db.scalars(stmt).all()
    items = []
    for row in rows:
        detail = db.scalar(
            select(FeedbackDetail).where(FeedbackDetail.feedback_id == row.id)
        )
        items.append(
            {
                "id": row.id,
                "source": row.source,
                "category": row.category,
                "message": row.message,
                "status": row.status,
                "created_at": row.created_at,
                "kind": detail.kind if detail else "",
                "priority": detail.priority if detail else "",
                "severity": detail.severity if detail else "",
                "game_version": detail.game_version if detail else "",
            }
        )
    return templates.TemplateResponse(
        "feedback.html", context(request, db, title="社区反馈", feedback=items, status=status or "")
    )


@router.post("/feedback/{feedback_id}/status")
def feedback_status_web(
    feedback_id: int, request: Request, csrf_token: str = Form(default=""),
    status: str = Form(default="triaged"), db: Session = Depends(get_db),
):
    _guard_csrf(request, csrf_token)
    row = db.get(Feedback, feedback_id)
    if not row:
        return _redirect("/feedback?err=反馈不存在")
    if status not in {"open", "triaged", "closed"}:
        return _redirect("/feedback?err=非法状态")
    row.status = status
    db.commit()
    return _redirect("/feedback?msg=状态已更新")


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request, db: Session = Depends(get_db)):
    audit_rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(40)).all()
    ai_config = get_ai_config(db)
    ollama_models = list_ollama_models() if ai_config.vision_provider=="ollama" else []
    vision_capability = None
    if ai_config.vision_provider in {"ollama", "openai"}:
        try:
            vision_capability = check_model_capability(
                ai_config.vision_provider, ai_config.vision_model
            ).to_dict()
        except VisionError as exc:
            vision_capability = {"vision": False, "reason": str(exc)}
    return templates.TemplateResponse(
        "settings.html",
        context(
            request, db, title="系统设置", integrations=settings.integration_status(),
            warnings=settings.security_warnings(), audit_rows=audit_rows,
            scheduler_started=get_state(db, "scheduler_started_at", ""),
            last_scan=get_state(db, "last_scan_at", ""),
            last_publish=get_state(db, "last_publish_at", ""),
            ai_config=ai_config, ollama_models=ollama_models,
            vision_capability=vision_capability,
            auth_statuses=all_publisher_statuses(),
        ),
    )


@router.post("/settings/ai")
def save_ai_settings(
    request: Request,
    csrf_token: str = Form(default=""),
    text_provider: str = Form(default="mock"),
    text_model: str = Form(default="mock-v1"),
    vision_provider: str = Form(default="ollama"),
    vision_model: str = Form(default="qwen2.5vl:3b"),
    vision_max_frames: int = Form(default=2),
    db: Session = Depends(get_db),
):
    _guard_csrf(request, csrf_token)
    vision_provider = vision_provider.lower()
    if settings.desktop_auth:
        if vision_provider not in ("ollama","local"):raise HTTPException(400)
        text_provider,text_model=vision_provider,vision_model
    if vision_provider in {"ollama", "openai"}:
        try:
            cap = check_model_capability(vision_provider, vision_model)
        except VisionError as exc:
            return _redirect(f"/settings?err=视觉模型不可用：{exc}")
        if not cap.vision:
            return _redirect(
                f"/settings?err=所选模型不具备视觉能力：{cap.reason}。"
                "请选择 qwen2.5vl:3b 或其他真正支持图像的模型。"
            )
    if vision_provider == "mock" and not settings.allow_content_without_vision:
        return _redirect(
            "/settings?err=mock 视觉模型不会看图，当前配置禁止生成内容。"
            "请选择真实视觉模型，或显式开启 ALLOW_CONTENT_WITHOUT_VISION 仅用于测试。"
        )
    try:
        cfg = save_ai_config(
            db,
            text_provider=text_provider,
            text_model=text_model,
            vision_provider=vision_provider,
            vision_model=vision_model,
            max_frames=vision_max_frames,
        )
    except ValueError as exc:
        return _redirect(f"/settings?err={exc}")
    return _redirect(
        f"/settings?msg=模型配置已保存：文本 {cfg.text_provider}/{cfg.text_model}，"
        f"视觉 {cfg.vision_provider}/{cfg.vision_model}"
    )


@router.get("/healthz")
def healthz(db: Session = Depends(get_db)):
    return {
        "ok": True,
        "paused": is_paused(db),
        "ffmpeg": ffmpeg_available(),
        "studio":settings.studio_id,
        "db": settings.database_url.split(":")[0],
        "time": utcnow().isoformat(),
    }
