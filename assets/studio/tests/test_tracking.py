from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

from app.config import settings
from app.services.games import ensure_default_game, parse_steam_app_id
from app.services.tracking import build_tracking_url, links_for_pack


def test_parse_steam_app_id():
    assert parse_steam_app_id("https://store.steampowered.com/app/123456/Game/") == "123456"
    assert parse_steam_app_id("https://store.steampowered.com/") == ""


def test_game_seed_has_unique_id_and_app_id(db):
    game = ensure_default_game(db)
    db.commit()
    assert game.game_id
    assert game.steam_app_id == settings.steam_app_id
    again = ensure_default_game(db)
    assert again.id == game.id
    assert again.game_id == game.game_id


def test_tracking_url_preserves_existing_query_and_adds_utm():
    url = build_tracking_url(
        store_url="https://store.steampowered.com/app/123456/Game/?ref=home",
        game_id="my-game",
        platform="tiktok",
        content_id="pack7_tiktok",
        term="video",
        campaign="launch",
    )
    parts = urlsplit(url)
    query = parse_qs(parts.query)
    assert query["ref"] == ["home"]
    assert query["utm_source"] == ["tiktok"]
    assert query["utm_medium"] == ["social"]
    assert query["utm_campaign"] == ["launch"]
    assert query["utm_content"] == ["pack7_tiktok"]
    assert query["utm_id"] == ["my-game"]
    assert query["utm_term"] == ["video"]


def test_links_for_pack_covers_all_platforms():
    links = links_for_pack(settings.game_store_url, "my-game", 7, "video")
    assert set(links) == {"x", "youtube_shorts", "tiktok"}
    assert all("utm_source=" in url for url in links.values())
    assert all("utm_id=my-game" in url for url in links.values())
