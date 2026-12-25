from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import ContentPack, Game, SteamMetric
from app.utils import slugify


def parse_steam_app_id(value: str | None) -> str:
    match = re.search(r"/app/(\d+)", value or "")
    return match.group(1) if match else ""


def default_game_id() -> str:
    return (settings.game_id or slugify(settings.game_name, "game")).strip()[:80]


def default_steam_app_id() -> str:
    return (settings.steam_app_id or parse_steam_app_id(settings.game_store_url)).strip()[:40]


def ensure_default_game(db: Session) -> Game:
    game_id = default_game_id()
    game = db.scalar(select(Game).where(Game.game_id == game_id))
    app_id = default_steam_app_id()
    if game is None:
        game = Game(game_id=game_id, name=settings.game_name, steam_app_id=app_id,
                    store_url=settings.game_store_url)
        db.add(game)
        db.flush()
    else:
        game.name = settings.game_name
        game.store_url = settings.game_store_url
        if app_id and not game.steam_app_id:
            game.steam_app_id = app_id
    # Backfill old rows created before multi-game support.
    for pack in db.scalars(
        select(ContentPack).where(ContentPack.game_id == "")
    ).all():
        pack.game_id = game_id
    for metric in db.scalars(
        select(SteamMetric).where(SteamMetric.game_id == "")
    ).all():
        metric.game_id = game_id
    return game


def list_games(db: Session) -> list[Game]:
    return list(db.scalars(select(Game).order_by(Game.name)).all())
