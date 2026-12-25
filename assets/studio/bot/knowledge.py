from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path

log = logging.getLogger("discord-bot.knowledge")
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / "bot" / "community.json"


class KnowledgeBase:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path or os.getenv("KNOWLEDGE_PATH", DEFAULT_PATH))
        self.data: dict = {}
        self.faq: list[dict] = []
        self.roadmap_items: list[dict] = []
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            log.error("知识库不存在: %s", self.path)
            self.data = {}
            self.faq = []
            self.roadmap_items = []
            return
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            log.error("知识库解析失败: %s", exc)
            self.data = {}
            self.faq = []
            self.roadmap_items = []
            return
        self.faq = [
            item for item in self.data.get("faq", [])
            if item.get("confirmed") is True and item.get("answer") and item.get("question")
        ]
        self.roadmap_items = [
            item for item in self.data.get("roadmap", [])
            if item.get("public") is True and item.get("title")
        ]
        log.info("知识库 v%s: FAQ=%s 公开路线图=%s",
                 self.data.get("version"), len(self.faq), len(self.roadmap_items))

    @property
    def game(self) -> dict:
        game = self.data.get("game") or {}
        return game if game.get("confirmed") is True else {}

    def topics(self) -> list[dict]:
        return [{"id": item["id"], "question": item["question"]} for item in self.faq]

    def match_faq(self, query: str) -> dict | None:
        text = re.sub(r"\s+", " ", (query or "").strip().lower())
        if not text:
            return None
        best: tuple[int, dict] | None = None
        words = set(re.findall(r"[a-z0-9]{2,}", text))
        for item in self.faq:
            score = 0
            for alias in item.get("aliases", []):
                alias_l = str(alias).lower()
                if alias_l and alias_l in text:
                    score += 4
                elif alias_l in words:
                    score += 3
            for word in words:
                if word in item["question"].lower():
                    score += 1
            if score and (best is None or score > best[0]):
                best = (score, item)
        return best[1] if best else None

    def help_text(self, topic: str = "") -> tuple[str, dict | None]:
        if not topic.strip():
            if not self.faq:
                return ("知识库暂无已确认的 FAQ。请使用 /support 联系人工。", None)
            lines = ["可用主题："] + [f"- {item['question']}" for item in self.faq]
            return "\n".join(lines), None
        item = self.match_faq(topic)
        if item is None:
            return (
                "我无法从已确认的知识库中确认这个问题，因此不会猜测答案。\n"
                "你可以使用 `/support` 转交人工支持，或换个关键词再试。",
                None,
            )
        return item["answer"], item

    def steam_url(self) -> str:
        game = self.game
        url = game.get("store_url") or os.getenv("GAME_STORE_URL", "")
        return str(url).strip()

    def roadmap_text(self) -> str:
        if not self.roadmap_items:
            return "目前没有已公开确认的开发计划。未公布的内容不会被猜测或用日期填充。"
        lines = ["已公开的开发计划：", ""]
        for item in self.roadmap_items:
            eta = item.get("eta") or "Not announced"
            lines.append(f"**{item['title']}** · {item.get('status', 'planned')}")
            if item.get("description"):
                lines.append(item["description"])
            lines.append(f"时间：{eta}")
            lines.append("")
        return "\n".join(lines).strip()

    def game_text(self) -> str:
        game = self.game
        if not game:
            return "游戏资料尚未在知识库中确认。"
        fields = [f"**{game.get('name', '')}**", game.get("description", "")]
        if game.get("platforms"):
            fields.append(f"平台：{', '.join(game['platforms'])}")
        return "\n\n".join(part for part in fields if part)
