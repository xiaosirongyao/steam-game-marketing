from __future__ import annotations

import asyncio
import os
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

import httpx

from bot.knowledge import KnowledgeBase

UI_PAUSED = "AI 自动回复已暂停。你仍可使用 /help、/steam、/roadmap，或使用 /support 转交人工。"


class RateLimiter:
    def __init__(self, max_attempts: int = 6, window_seconds: int = 60):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def allowed(self, key: str) -> bool:
        now = time.time()
        bucket = self._buckets[key]
        while bucket and now - bucket[0] > self.window_seconds:
            bucket.popleft()
        if len(bucket) >= self.max_attempts:
            return False
        bucket.append(now)
        return True

    def reset(self, key: str) -> None:
        self._buckets.pop(key, None)


class CommunityAPI:
    def __init__(self, base_url: str | None = None, api_key: str | None = None, timeout: float = 30):
        self.base_url = (base_url or os.getenv("APP_BASE_URL", "http://127.0.0.1:8088")).rstrip("/")
        self.api_key = api_key if api_key is not None else os.getenv("API_KEY", "")
        self.timeout = timeout

    async def _post(self, path: str, payload: dict) -> dict:
        if not self.api_key:
            raise RuntimeError("API_KEY 未配置")
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                f"{self.base_url}{path}",
                json=payload,
                headers={"X-API-Key": self.api_key},
            )
            if resp.status_code >= 400:
                raise RuntimeError(f"本地 API {resp.status_code}: {resp.text[:200]}")
            return resp.json()

    async def _get(self, path: str) -> dict:
        if not self.api_key:
            raise RuntimeError("API_KEY 未配置")
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(
                f"{self.base_url}{path}", headers={"X-API-Key": self.api_key}
            )
            if resp.status_code >= 400:
                raise RuntimeError(f"本地 API {resp.status_code}: {resp.text[:200]}")
            return resp.json()

    async def report(self, payload: dict) -> dict:
        return await self._post("/api/discord/report", payload)

    async def pause(self, paused: bool, actor: str, reason: str = "") -> dict:
        return await self._post(
            "/api/discord/pause",
            {"paused": paused, "actor": actor, "reason": reason},
        )

    async def settings(self) -> dict:
        return await self._get("/api/discord/settings")

    async def summary(self, day: str | None = None) -> dict:
        return await self._post("/api/discord/summary", {"day": day})


class CommunityCore:
    def __init__(
        self,
        knowledge: KnowledgeBase | None = None,
        api: CommunityAPI | Any | None = None,
        rate_limiter: RateLimiter | None = None,
    ):
        self.kb = knowledge or KnowledgeBase()
        self.api = api or CommunityAPI()
        self.rate_limiter = rate_limiter or RateLimiter()

    def reload(self) -> None:
        self.kb.load()

    def allow(self, user_id: str) -> bool:
        return self.rate_limiter.allowed(f"user:{user_id}")

    def help(self, topic: str = "") -> str:
        text, _ = self.kb.help_text(topic)
        return text

    def steam(self) -> str:
        url = self.kb.steam_url()
        if not url:
            return "Steam 链接尚未在知识库中确认，请使用 /support 联系人工。"
        return f"官方 Steam 商店页：{url}"

    def roadmap(self) -> str:
        return self.kb.roadmap_text()

    def game(self) -> str:
        return self.kb.game_text()

    async def ask(self, question: str) -> str:
        try:
            settings = await self.api.settings()
        except Exception:
            return "自动回复状态不可用，已转人工。请使用 /support。"
        if settings.get("ai_paused"):
            return UI_PAUSED + (f"\n原因：{settings.get('pause_reason')}" if settings.get("pause_reason") else "")
        answer, item = self.kb.help_text(question)
        if item is None:
            return (
                "我无法从已确认的知识库中确认这个答案，因此不会猜测。\n"
                "请使用 `/support` 转交人工支持。"
            )
        return answer

    async def submit_report(
        self,
        *,
        kind: str,
        user_id: str,
        external_id: str,
        summary: str,
        severity: str = "normal",
        version: str = "",
        platform: str = "",
        steps: str = "",
        expected: str = "",
        actual: str = "",
        extra: dict | None = None,
    ) -> str:
        payload = {
            "source": "discord",
            "external_id": external_id,
            "kind": kind,
            "summary": summary,
            "author_id": user_id,
            "severity": severity,
            "game_version": version,
            "platform": platform,
            "steps": steps,
            "expected": expected,
            "actual": actual,
            "extra": extra or {},
        }
        try:
            result = await self.api.report(payload)
        except Exception as exc:  # noqa: BLE001
            return f"提交失败，请稍后重试或直接使用 /support。({type(exc).__name__})"
        ticket = result.get("id")
        category = result.get("category")
        priority = result.get("priority")
        if result.get("deduplicated"):
            return f"该报告已记录（工单 #{ticket}，分类 {category}）。"
        return (
            f"已记录工单 **#{ticket}**，分类 `{category}`，优先级 `{priority}`。\n"
            "人工会查看；请勿在频道中发送密码、Token 或个人信息。"
        )

    async def admin_status(self) -> str:
        try:
            settings = await self.api.settings()
        except Exception:
            return "无法读取自动回复状态。"
        state = "已暂停" if settings.get("ai_paused") else "运行中"
        reason = settings.get("pause_reason") or ""
        return f"AI 自动回复：{state}" + (f"\n原因：{reason}" if reason else "")

    async def set_paused(self, paused: bool, actor: str, reason: str = "") -> str:
        try:
            result = await self.api.pause(paused, actor, reason)
        except Exception as exc:  # noqa: BLE001
            return f"操作失败：{type(exc).__name__}"
        state = "已暂停" if result.get("ai_paused") else "已恢复"
        return f"AI 自动回复{state}。"
