from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.constants import PLATFORMS


def build_tracking_url(
    *,
    store_url: str,
    game_id: str,
    platform: str,
    content_id: str,
    campaign: str | None = None,
    medium: str = "social",
    term: str = "",
    extra: dict | None = None,
) -> str:
    """Build a Steam UTM URL without touching unrelated query parameters."""
    if not store_url:
        raise ValueError("Steam store URL 为空")
    parts = urlsplit(store_url)
    if not parts.scheme or not parts.netloc:
        raise ValueError("Steam store URL 必须包含 scheme 与 host")
    params = parse_qsl(parts.query, keep_blank_values=True)
    add = {
        "utm_source": platform,
        "utm_medium": medium,
        "utm_campaign": campaign or game_id,
        "utm_content": content_id,
        "utm_id": game_id,
    }
    if term:
        add["utm_term"] = term
    if extra:
        add.update({str(k): str(v) for k, v in extra.items() if v is not None})
    keys = {k for k, _ in params}
    for key, value in add.items():
        if not value:
            continue
        if key in keys:
            params = [(k, value if k == key else v) for k, v in params]
        else:
            params.append((key, value))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(params), parts.fragment))


def links_for_pack(store_url: str, game_id: str, pack_id: int, asset_kind: str = "") -> dict:
    return {
        platform: build_tracking_url(
            store_url=store_url,
            game_id=game_id,
            platform=platform,
            content_id=f"pack{pack_id}_{platform}",
            term=asset_kind,
        )
        for platform in PLATFORMS
    }
