from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    language: str = "zh"
    showcase: bool = False
    studio_id: str = ""
    desktop_auth: bool = False
    buffer_client_id: str = ""
    n8n_port: int = 0
    app_name: str = "Steam AI Marketing Agent"
    env: str = "demo"
    app_host: str = "127.0.0.1"
    app_port: int = 8088
    app_base_url: str = "http://127.0.0.1:8088"

    secret_key: str = "dev-only-change-me"
    admin_username: str = "admin"
    admin_password: str = "CHANGE_ME"
    api_key: str = "demo-api-key-change-me"
    session_ttl_minutes: int = 720
    trusted_hosts: str = "127.0.0.1,localhost"
    allow_insecure_demo_passwords: bool = True

    database_url: str = "sqlite:///./data/app.db"

    data_dir: str = "./data"
    assets_dir: str = "./data/assets"
    outputs_dir: str = "./data/outputs"
    steam_csv_dir: str = "./data/steam_csv"
    social_csv_dir: str = "./data/social_csv"

    game_name: str = "Your Indie Game"
    game_id: str = ""
    steam_app_id: str = ""
    game_tagline: str = "One sentence that sells the fantasy."
    game_genre: str = "Action Roguelike"
    game_store_url: str = "https://store.steampowered.com/"
    game_description: str = "Short factual description of your game."
    game_target_audience: str = "PC players"
    game_tone: str = "confident, playful, never hyperbolic"
    game_brief_file: str = "./data/game_brief.md"

    ai_provider: str = "mock"
    ai_fallback_to_mock: bool = True
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.1:8b"
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    vision_provider: str = "ollama"
    vision_model: str = "qwen2.5vl:3b"
    vision_max_frames: int = 2
    vision_timeout_seconds: int = 300
    vision_image_max_width: int = 960
    allow_content_without_vision: bool = False
    allow_simulated_test_assets: bool = True
    openai_vision_model: str = "gpt-4o-mini"

    run_scheduler: bool = True
    auto_weekly_report: bool = True
    auto_scan_enabled: bool = True
    scan_interval_seconds: int = 120
    auto_generate_video: bool = True
    auto_build_videos: bool = True
    auto_publish: bool = False
    enable_real_publishing: bool = False
    emergency_pause: bool = False
    max_publish_retries: int = 3
    publish_retry_delay_seconds: int = 300
    max_short_video_seconds: int = 30
    auto_highlight: bool = True
    highlight_min_source_seconds: int = 45
    highlight_clip_seconds: int = 10
    highlight_max_clips: int = 3
    highlight_candidates: int = 6
    highlight_scene_threshold: float = 0.3
    burn_subtitles: bool = False
    font_file: str = ""

    ffmpeg_bin: str = "ffmpeg"
    ffprobe_bin: str = "ffprobe"

    buffer_mode: str = "mock"
    x_mode: str = "mock"
    youtube_mode: str = "mock"
    tiktok_mode: str = "mock"

    mock_mode: bool = True
    buffer_access_token: str = ""
    buffer_profile_ids: str = ""
    buffer_api_base: str = "https://api.bufferapp.com/1"
    buffer_api_key: str = ""
    buffer_organization_id: str = ""
    buffer_channel_x: str = ""
    buffer_channel_youtube: str = ""
    buffer_channel_tiktok: str = ""
    public_media_base_url: str = ""
    youtube_privacy: str = "private"

    x_user_access_token: str = ""
    x_user_id: str = ""

    youtube_client_id: str = ""
    youtube_client_secret: str = ""
    youtube_refresh_token: str = ""

    tiktok_access_token: str = ""

    discord_bot_token: str = ""
    discord_application_id: str = ""
    discord_guild_id: str = ""
    discord_support_channel_id: str = ""
    discord_admin_user_ids: str = ""


    @property
    def data_path(self) -> Path:
        return self._resolve(self.data_dir)

    @property
    def assets_path(self) -> Path:
        return self._resolve(self.assets_dir)

    @property
    def outputs_path(self) -> Path:
        return self._resolve(self.outputs_dir)

    @property
    def steam_csv_path(self) -> Path:
        return self._resolve(self.steam_csv_dir)

    @property
    def social_csv_path(self) -> Path:
        return self._resolve(self.social_csv_dir)

    @property
    def brief_path(self) -> Path:
        return self._resolve(self.game_brief_file)

    @property
    def outbox_path(self) -> Path:
        return self.outputs_path / "outbox"

    @property
    def drafts_path(self) -> Path:
        return self.outputs_path / "drafts"

    @property
    def reports_path(self) -> Path:
        return self.outputs_path / "reports"

    @property
    def content_path(self) -> Path:
        return self.outputs_path / "content"

    @property
    def asset_artifacts_path(self) -> Path:
        return self.outputs_path / "assets"

    @property
    def videos_path(self) -> Path:
        return self.outputs_path / "videos"

    @property
    def trusted_host_list(self) -> list[str]:
        return [h.strip() for h in self.trusted_hosts.split(",") if h.strip()]

    @property
    def buffer_profile_id_list(self) -> list[str]:
        return [p.strip() for p in self.buffer_profile_ids.split(",") if p.strip()]

    @property
    def discord_admin_id_list(self) -> list[str]:
        return [p.strip() for p in self.discord_admin_user_ids.split(",") if p.strip()]

    @property
    def is_demo(self) -> bool:
        return self.env.lower() == "demo"

    def ensure_dirs(self) -> None:
        for path in (
            self.data_path,
            self.assets_path,
            self.outputs_path,
            self.steam_csv_path,
            self.social_csv_path,
            self.outbox_path,
            self.drafts_path,
            self.reports_path,
            self.videos_path,
            self.content_path,
            self.asset_artifacts_path,
        ):
            path.mkdir(parents=True, exist_ok=True)

    def integration_status(self) -> dict[str, dict[str, object]]:
        """Return configuration state without ever exposing secret values."""
        return {
            "ai": {
                "provider": self.ai_provider,
                "ollama_model": self.ollama_model,
                "openai_key_set": bool(self.openai_api_key),
                "vision_provider": self.vision_provider,
                "vision_model": self.vision_model,
                "vision_max_frames": self.vision_max_frames,
            },
            "buffer": {
                "mode": "mock" if self.mock_mode else self.buffer_mode,
                "api_key_set": bool(self.buffer_api_key),
                "channels": {
                    "x": bool(self.buffer_channel_x),
                    "youtube": bool(self.buffer_channel_youtube),
                    "tiktok": bool(self.buffer_channel_tiktok),
                },
                "public_media_base_url": bool(self.public_media_base_url),
            },
            "x": {"mode": self.x_mode, "token_set": bool(self.x_user_access_token)},
            "youtube": {
                "mode": self.youtube_mode,
                "oauth_set": bool(self.youtube_refresh_token and self.youtube_client_id),
            },
            "tiktok": {"mode": self.tiktok_mode, "token_set": bool(self.tiktok_access_token)},
            "real_publishing": self.enable_real_publishing,
            "mock_mode": self.mock_mode,
            "auto_publish": self.auto_publish,
        }

    def security_warnings(self) -> list[str]:
        warnings: list[str] = []
        if self.secret_key == "dev-only-change-me" or len(self.secret_key) < 32:
            warnings.append("SECRET_KEY 过短或仍是默认值，请生成随机值。")
        if self.api_key.startswith("demo-") or len(self.api_key) < 24:
            warnings.append("API_KEY 过短或仍是演示值，请生成随机值。")
        if self.admin_password in {"CHANGE_ME", "CHANGE_ME_STRONG_PASSWORD"} or len(self.admin_password) < 12:
            warnings.append("ADMIN_PASSWORD 仍是演示值，请修改。")
        if not self.is_demo and self.allow_insecure_demo_passwords:
            warnings.append("生产环境不应启用 ALLOW_INSECURE_DEMO_PASSWORDS。")
        return warnings

    @staticmethod
    def _resolve(value: str) -> Path:
        p = Path(value)
        return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()

    @staticmethod
    def generate_secret() -> str:
        return secrets.token_urlsafe(48)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
if settings.desktop_auth and settings.env != "test":
    import json
    profile = json.loads((settings.data_path/"profile.json").read_text(encoding="utf-8"))
    settings.game_name = profile["name"]
    settings.game_tagline = profile["tagline"] or settings.game_name
    settings.auto_publish = settings.enable_real_publishing = False
    settings.x_mode = settings.youtube_mode = settings.tiktok_mode = "export"
    settings.mock_mode = False
