from __future__ import annotations

import shutil
from pathlib import Path
from threading import RLock
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.constants import PLATFORMS
from app.models import Asset, ContentPack, PublishTask
from app.schemas import EditorialManifest
from app.services.games import ensure_default_game
from app.services.ingest import classify, scan_assets
from app.services.media import probe_media
from app.services.pipeline import (
    asset_processing_lock, create_pack_posts, process_asset, publish_now, upsert_media_artifact,
)
from app.services.publishers import get_publisher
from app.services.release_policy import real_release_blocker
from app.services.review import approve_post, content_hash
from app.services.state import audit, is_paused
from app.services.video import resolve_media_path
from app.utils import sha256_file, sha256_text

_publish_lock = RLock()
_finished = {"published", "draft", "exported"}
_actionable = {"pending_approval", "approved", "scheduled", "failed"}


def save_upload(upload: UploadFile, target: Path, limit: int) -> None:
    size = 0
    with target.open("xb") as out:
        while chunk := upload.file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                raise ValueError("文件超过大小限制。")
            out.write(chunk)
    if not size:
        raise ValueError("上传的文件为空。")


def process_one(db: Session, asset: Asset, *, force: bool = False) -> ContentPack | None:
    with asset_processing_lock:
        previous = db.scalar(select(ContentPack).where(
            ContentPack.asset_id == asset.id,
        ).order_by(ContentPack.id.desc()).limit(1))
        regenerate = force or bool(previous and previous.status == "rejected")
        if previous and not regenerate:
            return previous
        pack = process_asset(db, asset, force=regenerate)
        if pack is None and "视觉模型未返回 JSON" in (asset.error or ""):
            pack = process_asset(db, asset, force=regenerate)
        return pack


def accept_source(db: Session, upload: UploadFile) -> Asset:
    filename = Path((upload.filename or "").replace("\\", "/")).name
    if not filename or ":" in filename or filename.startswith(".") or classify(Path(filename)) != "video":
        raise ValueError("请选择 MP4、MOV、AVI 或其他受支持的视频。")
    settings.ensure_dirs()
    folder = settings.assets_path
    staged = folder / f".{uuid4().hex}.upload"
    try:
        save_upload(upload, staged, 2 * 1024**3)
        digest = sha256_file(staged)
        with asset_processing_lock:
            existing = db.scalar(select(Asset).where(Asset.sha256 == digest))
            if existing and (folder / existing.rel_path).is_file():
                return existing
            target = folder / filename
            if existing:
                target = folder / existing.rel_path
            elif target.exists():
                target = target.with_stem(f"{target.stem[:100]}-{uuid4().hex[:8]}")
            target.parent.mkdir(parents=True, exist_ok=True)
            staged.rename(target)
            if existing:
                return existing
            scan_assets(db, trigger="workbench")
            asset = db.scalar(select(Asset).where(Asset.sha256 == digest))
            if asset is None:
                raise ValueError("文件已保存，但素材入库失败。")
            return asset
    finally:
        staged.unlink(missing_ok=True)


def import_editorial(
    db: Session, asset: Asset, manifest: EditorialManifest,
    horizontal: UploadFile, vertical: UploadFile, actor: str,
) -> ContentPack:
    if asset.kind != "video" or (asset.meta_json or {}).get("simulated"):
        raise ValueError("请选择真实视频素材。")
    settings.ensure_dirs()
    staging = settings.outputs_path / f".editorial-{uuid4().hex}"
    staging.mkdir()
    destination = None
    try:
        cuts = {"landscape": horizontal, "vertical": vertical}
        digests = []
        for orientation, upload in cuts.items():
            if Path(upload.filename or "").suffix.lower() != ".mp4":
                raise ValueError("请提交 MP4 成片。")
            staged = staging / f"{orientation}.mp4"
            save_upload(upload, staged, 512 * 1024**2)
            info = probe_media(staged)
            width, height = info["width"], info["height"]
            expected_ratio = 16 / 9 if orientation == "landscape" else 9 / 16
            if not width or not height or abs(width / height - expected_ratio) > 0.015 or not info["duration"]:
                raise ValueError(f"{orientation} 成片无法读取或画幅不正确。")
            digests.append(sha256_file(staged))

        key = sha256_text(f"editorial:{asset.id}:{manifest.model_dump_json(exclude_none=True)}:{':'.join(digests)}")
        with asset_processing_lock:
            existing = db.scalar(select(ContentPack).where(ContentPack.dedupe_key == key))
            if existing:
                return existing
            replaced = None
            if manifest.replaces_pack_id:
                replaced = db.get(ContentPack, manifest.replaces_pack_id, with_for_update=True)
                if not replaced or replaced.asset_id != asset.id or replaced.status not in {"pending", "pending_review"}:
                    raise ValueError("只能替换同一素材下尚未发布的预览。")
                if (replaced.platform_variants or {}).get("_review", {}).get("replaced_by"):
                    raise ValueError("该预览已有新版本。")
            game = ensure_default_game(db)
            variants = manifest.platforms.model_dump()
            variants["_review"] = {"summary_zh": manifest.summary_zh, "notes_zh": manifest.notes_zh}
            pack = ContentPack(
                asset_id=asset.id, game_id=game.game_id, title=manifest.title, hook=manifest.hook,
                body=manifest.body, hashtags=manifest.hashtags, highlights=[],
                video_edit_notes=manifest.notes_zh, platform_variants=variants, compliance_notes="",
                ai_provider="editorial", ai_model="Codex", dedupe_key=key, status="pending_review",
            )
            db.add(pack)
            db.flush()
            if replaced:
                variants_old = dict(replaced.platform_variants or {})
                notes_old = dict(variants_old.get("_review", {}))
                notes_old["replaced_by"] = pack.id
                variants_old["_review"] = notes_old
                replaced.platform_variants = variants_old
            create_pack_posts(db, pack, asset, game)
            destination = settings.videos_path / f"pack_{pack.id}"
            staging.rename(destination)
            for post in pack.posts:
                orientation = "vertical" if post.platform in {"youtube_shorts", "tiktok"} else "landscape"
                path = destination / f"{orientation}.mp4"
                artifact = upsert_media_artifact(db, asset, str(path), "cut", pack=pack,
                    platform="9:16" if orientation == "vertical" else "16:9")
                post.video_path = artifact.path
            asset.status = "analyzed"
            asset.error = None
            audit(db, actor, "editorial_imported", "pack", pack.id, {"asset_id": asset.id})
            db.commit()
            destination = None
            return pack
    except Exception:
        db.rollback()
        if destination is not None and not staging.exists():
            shutil.rmtree(destination, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def release_preview(db: Session, pack: ContentPack) -> tuple[list[dict], str]:
    order = {platform: index for index, platform in enumerate(PLATFORMS)}
    posts = sorted((post for post in pack.posts if post.platform in order), key=lambda post: order[post.platform])
    rows = []
    for post in posts:
        decision = get_publisher(post.platform)
        task = db.scalar(select(PublishTask).where(PublishTask.post_id == post.id).order_by(PublishTask.id.desc()).limit(1))
        mode = task.mode if task and post.status in _finished else decision.publisher.mode
        real_allowed = settings.mock_mode or settings.enable_real_publishing or mode in {"mock", "draft", "export"}
        rows.append({
            "post": post,
            "mode": mode,
            "eligible": post.status in _actionable and real_allowed,
        })
    revision = sha256_text("\n".join(f"{row['post'].id}:{row['mode']}:{content_hash(row['post'])}" for row in rows))
    return rows, revision


def release_blocker(pack: ContentPack) -> str:
    if replacement := (pack.platform_variants or {}).get("_review", {}).get("replaced_by"):
        return f"该预览已有新版本 #{replacement}。"
    if pack.status == "rejected":
        return "此版本已退回，请使用改好的版本。"
    if not pack.asset or (pack.asset.meta_json or {}).get("simulated"):
        return "这是一份测试素材，请使用实机视频。"
    if "fallback" in (pack.ai_provider or "") or (pack.ai_provider or "") == "mock":
        return "模型只生成了备用草稿，需要先核对画面、重写文案并制作可发布版本。"
    return ""


def approve_and_release(db: Session, pack: ContentPack, actor: str, post_ids: set[int], revision: str,
                        *, confirmation_note: str = "用户在对话中确认此版本") -> list[dict]:
    with _publish_lock:
        db.expire_all()
        rows, current = release_preview(db, pack)
        if current != revision:
            raise ValueError("内容或发布方式已经更新，请刷新预览后再确认。")
        if blocker := release_blocker(pack):
            raise ValueError(blocker)
        if is_paused(db):
            raise ValueError("发布已暂停，请先到高级设置恢复。")
        by_id = {row["post"].id: row for row in rows}
        if not post_ids or not post_ids <= by_id.keys():
            raise ValueError("请选择此内容包的发布渠道。")
        selected = [row for row in rows if row["post"].id in post_ids]
        for row in selected:
            post = row["post"]
            if post.status in _finished or post.status == "publishing":
                continue
            if not row["eligible"]:
                raise ValueError("所选渠道的当前状态无法发布，请刷新页面。")
            path = resolve_media_path(post.video_path)
            if pack.asset.kind == "video" and not (path and path.is_file()):
                raise ValueError(f"{post.platform} 缺少可预览成片，请重新处理素材。")
            publisher = get_publisher(post.platform).publisher
            if publisher.is_real and (reason := real_release_blocker(post, pack, publisher)):
                raise ValueError(f"{post.platform}：{reason}")

        results = []
        for row in selected:
            post = row["post"]
            if post.status == "pending_approval":
                approve_post(db, post.id, actor, note=confirmation_note)
            result = publish_now(db, post.id, actor)
            results.append(result)
        return results
