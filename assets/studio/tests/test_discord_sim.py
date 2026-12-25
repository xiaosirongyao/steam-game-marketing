from __future__ import annotations

import asyncio

import pytest

from bot.core import CommunityCore, RateLimiter
from bot.knowledge import KnowledgeBase


class FakeAPI:
    def __init__(self):
        self.paused = False
        self.reports = []
        self.pause_calls = []

    async def settings(self):
        return {"ai_paused": self.paused, "pause_reason": "test pause" if self.paused else ""}

    async def report(self, payload):
        self.reports.append(payload)
        return {
            "id": len(self.reports),
            "category": "bug" if payload["kind"] == "bug" else "support",
            "priority": "high",
            "deduplicated": False,
        }

    async def pause(self, paused, actor, reason=""):
        self.paused = paused
        self.pause_calls.append((paused, actor, reason))
        return {"ai_paused": paused, "pause_reason": reason}


def test_knowledge_only_confirmed_facts():
    kb = KnowledgeBase()
    assert kb.match_faq("wishlist") is not None
    assert kb.match_faq("completely unknown topic") is None
    assert "wishlist" in kb.help_text("wishlist")[0].lower()
    assert "无法" in kb.help_text("unknown topic")[0]
    assert kb.steam_url().startswith("https://")
    assert "没有已公开" in kb.roadmap_text()


def test_simulated_help_bug_feedback_support_and_pause():
    api = FakeAPI()
    core = CommunityCore(KnowledgeBase(), api=api)

    assert "Wishlist" in core.help("wishlist")
    assert "Steam" in core.steam()
    assert "无法" in core.help("unconfirmed feature")

    bug = asyncio.run(
        core.submit_report(
            kind="bug", user_id="u1", external_id="i1",
            summary="Crash on boss", steps="press parry", version="0.1",
        )
    )
    assert "工单" in bug
    assert api.reports[0]["kind"] == "bug"
    assert api.reports[0]["author_id"] == "u1"

    feedback = asyncio.run(
        core.submit_report(
            kind="feedback", user_id="u2", external_id="i2",
            summary="Add colorblind mode",
        )
    )
    assert "工单" in feedback

    support = asyncio.run(
        core.submit_report(
            kind="support", user_id="u3", external_id="i3",
            summary="Need human help", severity="high",
        )
    )
    assert "工单" in support

    paused = asyncio.run(core.set_paused(True, "admin", "maintenance"))
    assert "已暂停" in paused
    assert api.paused is True
    assert "已暂停" in asyncio.run(core.ask("wishlist"))
    resumed = asyncio.run(core.set_paused(False, "admin"))
    assert "已恢复" in resumed


def test_rate_limiter():
    limiter = RateLimiter(max_attempts=2, window_seconds=60)
    assert limiter.allowed("u1") is True
    assert limiter.allowed("u1") is True
    assert limiter.allowed("u1") is False
    assert limiter.allowed("u2") is True
    limiter.reset("u1")
    assert limiter.allowed("u1") is True


def test_unconfirmed_knowledge_entries_are_not_used(tmp_path):
    import json

    path = tmp_path / "kb.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "game": {"name": "Test", "store_url": "https://example.com", "confirmed": True},
                "faq": [
                    {"id": "x", "aliases": ["demo"], "question": "Demo?",
                     "answer": "Secret demo tomorrow", "confirmed": False}
                ],
                "roadmap": [
                    {"title": "Hidden", "public": False},
                    {"title": "Public", "public": True, "status": "confirmed"},
                ],
            }
        ),
        encoding="utf-8",
    )
    kb = KnowledgeBase(path)
    assert kb.match_faq("demo") is None
    assert "Secret" not in kb.help_text("demo")[0]
    assert "Public" in kb.roadmap_text()
    assert "Hidden" not in kb.roadmap_text()


def test_discord_admin_permission_and_channel_guard(monkeypatch):
    from types import SimpleNamespace
    pytest.importorskip("discord",reason="Optional requirements-bot.txt")
    import bot.discord_bot as discord_bot

    monkeypatch.setattr(discord_bot, "ADMIN_IDS", {999})
    monkeypatch.setattr(discord_bot, "SUPPORT_CHANNEL", "4242")
    admin = SimpleNamespace(
        user=SimpleNamespace(id=999, guild_permissions=SimpleNamespace(manage_guild=False)),
        guild=object(), channel_id=1,
    )
    member = SimpleNamespace(
        user=SimpleNamespace(id=123, guild_permissions=SimpleNamespace(manage_guild=False)),
        guild=object(), channel_id=1,
    )
    manager = SimpleNamespace(
        user=SimpleNamespace(id=124, guild_permissions=SimpleNamespace(manage_guild=True)),
        guild=object(), channel_id=1,
    )
    assert discord_bot.is_admin(admin) is True
    assert discord_bot.is_admin(member) is False
    assert discord_bot.is_admin(manager) is True
    assert discord_bot.channel_allowed(admin, "bug") is True
    assert discord_bot.channel_allowed(member, "bug") is False
    assert discord_bot.channel_allowed(manager, "bug") is True
    assert discord_bot.channel_allowed(member, "general") is True
