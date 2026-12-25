from __future__ import annotations

PLATFORMS = ("x", "youtube_shorts", "tiktok")

PLATFORM_LABELS = {
    "x": "X / Twitter",
    "youtube_shorts": "YouTube Shorts",
    "tiktok": "TikTok",
}

PLATFORM_LIMITS = {
    "x": 280,
    "youtube_shorts": 5000,
    "tiktok": 2200,
}

ASSET_STATUS = ("new", "analyzed", "failed", "ignored")
PACK_STATUS = ("pending", "pending_review", "approved", "rejected", "published", "failed")
POST_STATUS = (
    "pending_approval",
    "approved",
    "scheduled",
    "publishing",
    "published",
    "failed",
    "draft",
    "exported",
    "cancelled",
)

# 审批后才允许发布的状态
PUBLISHABLE_STATUSES = ("approved", "scheduled")

FEEDBACK_CATEGORIES = ("bug", "question", "idea", "performance", "support", "other")

VIDEO_PRESETS = {
    "youtube_shorts": {"width": 1080, "height": 1920, "max_seconds": 30},
    "tiktok": {"width": 1080, "height": 1920, "max_seconds": 30},
    "x": {"width": 1280, "height": 720, "max_seconds": 45},
}

SCHEDULE_OFFSETS_MINUTES = {
    "x": 15,
    "youtube_shorts": 60,
    "tiktok": 30,
}

# 每个平台每 24 小时最多自动发布的条数（本地限流，避免触发平台反垃圾）
DAILY_PUBLISH_CAP = {
    "x": 3,
    "youtube_shorts": 1,
    "tiktok": 2,
}
