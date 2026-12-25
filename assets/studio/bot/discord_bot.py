"""Official Discord community bot for an indie game studio.

Safety / privacy:
- Official Bot API only; no user-account automation.
- Slash commands only; no Message Content intent, no unsolicited DMs.
- Answers only from the confirmed knowledge base; unknown questions are handed to /support.
- Bug/feedback/support reports are sanitized and archived through the local API.
- /admin pause stops AI-generated replies; static FAQ/Steam/roadmap remain available.
"""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")

import discord  # noqa: E402
from discord import app_commands  # noqa: E402

from bot.core import CommunityCore, RateLimiter  # noqa: E402
from bot.knowledge import KnowledgeBase  # noqa: E402

ADMIN_IDS = {
    int(x) for x in os.getenv("DISCORD_ADMIN_USER_IDS", "").split(",") if x.strip().isdigit()
}
SUPPORT_CHANNEL = os.getenv("DISCORD_SUPPORT_CHANNEL_ID", "").strip()
GUILD_ID = os.getenv("DISCORD_GUILD_ID", "").strip()

log = logging.getLogger("discord-bot")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
try:
    (ROOT / "logs").mkdir(exist_ok=True)
    handler = RotatingFileHandler(
        ROOT / "logs" / "discord_bot.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(handler)
except OSError:
    pass

intents = discord.Intents.default()  # deliberately NO message_content
client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)
CORE = CommunityCore(KnowledgeBase(), rate_limiter=RateLimiter(max_attempts=6, window_seconds=60))


def is_admin(interaction: discord.Interaction) -> bool:
    if interaction.user.id in ADMIN_IDS:
        return True
    guild = interaction.guild
    return bool(guild and getattr(interaction.user.guild_permissions, "manage_guild", False))


def channel_allowed(interaction: discord.Interaction, scope: str) -> bool:
    if is_admin(interaction):
        return True
    if scope in {"support", "bug", "feedback"} and SUPPORT_CHANNEL:
        return str(interaction.channel_id) == SUPPORT_CHANNEL
    return True


async def preflight(interaction: discord.Interaction, scope: str = "general") -> bool:
    if interaction.guild is None:
        await interaction.response.send_message("请在服务器频道中使用该命令。", ephemeral=True)
        return False
    if not is_admin(interaction) and not CORE.allow(str(interaction.user.id)):
        await interaction.response.send_message(
            "操作过于频繁，请稍后再试（每分钟最多 6 次）。", ephemeral=True
        )
        return False
    if not channel_allowed(interaction, scope):
        await interaction.response.send_message(
            f"请在 <#{SUPPORT_CHANNEL}> 中使用该命令，避免刷屏。", ephemeral=True
        )
        return False
    return True


@client.event
async def on_ready() -> None:
    log.info("已登录为 %s", client.user)
    log.info("知识库: %s", CORE.kb.path)
    try:
        if GUILD_ID:
            guild = discord.Object(id=int(GUILD_ID))
            tree.copy_global_to(guild=guild)
            await tree.sync(guild=guild)
            log.info("已同步 guild %s 的 Slash Commands", GUILD_ID)
        else:
            await tree.sync()
            log.info("已同步全局 Slash Commands")
    except Exception:
        log.exception("Slash Command 同步失败")


@tree.command(name="help", description="查看已确认的游戏常见问题")
@app_commands.describe(topic="关键词，例如 demo / wishlist / platform")
@app_commands.guild_only()
async def help_command(interaction: discord.Interaction, topic: str = "") -> None:
    if not await preflight(interaction):
        return
    text = CORE.help(topic)
    await interaction.response.send_message(text[:1900], ephemeral=False)


@help_command.autocomplete("topic")
async def help_autocomplete(interaction: discord.Interaction, current: str):
    current = (current or "").lower()
    return [
        app_commands.Choice(name=t["question"][:100], value=t["id"])
        for t in CORE.kb.topics()
        if current in t["id"].lower() or current in t["question"].lower()
    ][:25]


@tree.command(name="steam", description="获取官方 Steam 商店链接")
@app_commands.guild_only()
async def steam_command(interaction: discord.Interaction) -> None:
    if not await preflight(interaction):
        return
    await interaction.response.send_message(CORE.steam())


@tree.command(name="roadmap", description="查看已公开的开发计划")
@app_commands.guild_only()
async def roadmap_command(interaction: discord.Interaction) -> None:
    if not await preflight(interaction):
        return
    await interaction.response.send_message(CORE.roadmap()[:1900])


@tree.command(name="ask", description="向知识库提问（仅回答已确认事实）")
@app_commands.describe(question="你的问题")
@app_commands.guild_only()
async def ask_command(interaction: discord.Interaction, question: str) -> None:
    if not await preflight(interaction):
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    answer = await CORE.ask(question)
    await interaction.followup.send(answer[:1900], ephemeral=True)


class BugModal(discord.ui.Modal, title="提交 Bug 报告"):
    summary = discord.ui.TextInput(
        label="发生了什么？", style=discord.TextStyle.paragraph, max_length=800
    )
    steps = discord.ui.TextInput(
        label="复现步骤", style=discord.TextStyle.paragraph, required=False, max_length=1200
    )
    expected = discord.ui.TextInput(label="预期行为", required=False, max_length=500)
    actual = discord.ui.TextInput(label="实际行为", required=False, max_length=500)
    version = discord.ui.TextInput(label="游戏版本", required=False, max_length=80)
    platform = discord.ui.TextInput(label="平台/系统", required=False, max_length=80)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        message = await CORE.submit_report(
            kind="bug",
            user_id=str(interaction.user.id),
            external_id=str(interaction.id),
            summary=self.summary.value,
            version=self.version.value,
            platform=self.platform.value,
            steps=self.steps.value,
            expected=self.expected.value,
            actual=self.actual.value,
        )
        await interaction.followup.send(message, ephemeral=True)


class FeedbackModal(discord.ui.Modal, title="提交玩家建议"):
    message = discord.ui.TextInput(
        label="建议内容", style=discord.TextStyle.paragraph, max_length=2000
    )
    category = discord.ui.TextInput(
        label="分类（idea / performance / other）", default="idea", max_length=30
    )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        result = await CORE.submit_report(
            kind="feedback",
            user_id=str(interaction.user.id),
            external_id=str(interaction.id),
            summary=self.message.value,
            extra={"category_hint": self.category.value, "kind": "feedback"},
        )
        await interaction.followup.send(result, ephemeral=True)


class SupportModal(discord.ui.Modal, title="人工支持请求"):
    issue = discord.ui.TextInput(
        label="需要什么帮助？", style=discord.TextStyle.paragraph, max_length=1500
    )
    urgency = discord.ui.TextInput(
        label="紧急程度（low / normal / high）", default="normal", max_length=20
    )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        result = await CORE.submit_report(
            kind="support",
            user_id=str(interaction.user.id),
            external_id=str(interaction.id),
            summary=self.issue.value,
            severity=self.urgency.value,
            extra={"kind": "support", "no_dm": True},
        )
        await interaction.followup.send(result, ephemeral=True)


@tree.command(name="reportbug", description="提交 Bug 报告（弹出表单）")
@app_commands.guild_only()
async def reportbug_command(interaction: discord.Interaction) -> None:
    if not await preflight(interaction, scope="bug"):
        return
    await interaction.response.send_modal(BugModal())


@tree.command(name="feedback", description="提交玩家建议（弹出表单）")
@app_commands.guild_only()
async def feedback_command(interaction: discord.Interaction) -> None:
    if not await preflight(interaction, scope="feedback"):
        return
    await interaction.response.send_modal(FeedbackModal())


@tree.command(name="support", description="创建人工支持请求（不发送私信）")
@app_commands.guild_only()
async def support_command(interaction: discord.Interaction) -> None:
    if not await preflight(interaction, scope="support"):
        return
    await interaction.response.send_modal(SupportModal())


admin_group = app_commands.Group(name="admin", description="管理员控制")


@admin_group.command(name="pause", description="暂停 AI 自动回复")
@app_commands.describe(reason="暂停原因")
@app_commands.guild_only()
async def admin_pause(interaction: discord.Interaction, reason: str = "manual pause") -> None:
    if not is_admin(interaction):
        await interaction.response.send_message("仅管理员可用。", ephemeral=True)
        return
    message = await CORE.set_paused(True, str(interaction.user.id), reason)
    await interaction.response.send_message(message, ephemeral=True)


@admin_group.command(name="resume", description="恢复 AI 自动回复")
@app_commands.guild_only()
async def admin_resume(interaction: discord.Interaction) -> None:
    if not is_admin(interaction):
        await interaction.response.send_message("仅管理员可用。", ephemeral=True)
        return
    message = await CORE.set_paused(False, str(interaction.user.id))
    await interaction.response.send_message(message, ephemeral=True)


@admin_group.command(name="status", description="查看 AI 自动回复与知识库状态")
@app_commands.guild_only()
async def admin_status(interaction: discord.Interaction) -> None:
    if not is_admin(interaction):
        await interaction.response.send_message("仅管理员可用。", ephemeral=True)
        return
    message = await CORE.admin_status()
    await interaction.response.send_message(
        f"{message}\n知识库 FAQ：{len(CORE.kb.faq)} 条，公开路线图：{len(CORE.kb.roadmap_items)} 条",
        ephemeral=True,
    )


@admin_group.command(name="reload", description="重新加载本地知识库")
@app_commands.guild_only()
async def admin_reload(interaction: discord.Interaction) -> None:
    if not is_admin(interaction):
        await interaction.response.send_message("仅管理员可用。", ephemeral=True)
        return
    CORE.reload()
    await interaction.response.send_message(
        f"知识库已重新加载：FAQ {len(CORE.kb.faq)} 条，公开路线图 {len(CORE.kb.roadmap_items)} 条。",
        ephemeral=True,
    )


tree.add_command(admin_group)


@client.event
async def on_app_command_error(
    interaction: discord.Interaction, error: app_commands.AppCommandError
) -> None:
    log.exception("Slash Command 错误: %s", error)
    try:
        if interaction.response.is_done():
            await interaction.followup.send("命令处理失败，请稍后重试或使用 /support。", ephemeral=True)
        else:
            await interaction.response.send_message(
                "命令处理失败，请稍后重试或使用 /support。", ephemeral=True
            )
    except Exception:
        log.exception("错误回复失败")


def main() -> None:
    token = os.getenv("DISCORD_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit(
            "DISCORD_BOT_TOKEN 未配置。请按 docs/PHASE5.md 在本地 .env 填写；不要发到聊天。"
        )
    client.run(token, log_handler=None)


if __name__ == "__main__":
    main()
