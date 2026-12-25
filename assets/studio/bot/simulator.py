"""Simulated Discord interactions without a Discord token.

Examples:
  python -m bot.simulator help --topic demo
  python -m bot.simulator reportbug --summary "Crash after boss" --version 0.1
  python -m bot.simulator feedback --summary "Please add remapping"
  python -m bot.simulator support --summary "Need human help"
  python -m bot.simulator admin-pause --reason "maintenance"
  python -m bot.simulator admin-status
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")

from bot.core import CommunityCore  # noqa: E402
from bot.knowledge import KnowledgeBase  # noqa: E402


async def run(args) -> str:
    core = CommunityCore(KnowledgeBase(args.knowledge))
    user_id = args.user_id
    if args.command == "help":
        return core.help(args.topic)
    if args.command == "steam":
        return core.steam()
    if args.command == "roadmap":
        return core.roadmap()
    if args.command == "ask":
        return await core.ask(args.question)
    if args.command in {"reportbug", "feedback", "support"}:
        kind = {"reportbug": "bug", "feedback": "feedback", "support": "support"}[args.command]
        return await core.submit_report(
            kind=kind,
            user_id=user_id,
            external_id=f"sim-{uuid.uuid4().hex}",
            summary=args.summary,
            severity=args.severity,
            version=args.version,
            platform=args.platform,
            steps=args.steps,
            expected=args.expected,
            actual=args.actual,
        )
    if args.command == "admin-pause":
        return await core.set_paused(True, user_id, args.reason)
    if args.command == "admin-resume":
        return await core.set_paused(False, user_id)
    if args.command == "admin-status":
        return await core.admin_status()
    raise SystemExit(f"unknown command {args.command}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulated Discord bot interactions")
    parser.add_argument("command", choices=[
        "help", "steam", "roadmap", "ask", "reportbug", "feedback",
        "support", "admin-pause", "admin-resume", "admin-status",
    ])
    parser.add_argument("--topic", default="", help="help topic")
    parser.add_argument("--question", default="", help="ask question")
    parser.add_argument("--summary", default="Simulated Discord report")
    parser.add_argument("--severity", default="normal")
    parser.add_argument("--version", default="")
    parser.add_argument("--platform", default="Windows PC")
    parser.add_argument("--steps", default="")
    parser.add_argument("--expected", default="")
    parser.add_argument("--actual", default="")
    parser.add_argument("--reason", default="simulated admin action")
    parser.add_argument("--user-id", default="100000000000000001")
    parser.add_argument("--knowledge", default=None)
    args = parser.parse_args()
    print(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
