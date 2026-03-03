"""Configuration module for Discord Spy."""

import os
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


def _parse_list(value: str | None) -> list[str]:
    """Parse comma-separated string into list."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def _parse_int_list(value: str | None) -> list[int]:
    """Parse comma-separated string into list of integers."""
    if not value:
        return []
    return [int(item.strip()) for item in value.split(",") if item.strip()]


@dataclass
class Config:
    """Application configuration."""

    # Discord
    discord_tokens: list[str] = field(default_factory=list)
    discord_channels: list[int] = field(default_factory=list)

    # OpenAI
    openai_api_key: str = ""
    openai_base_url: str | None = None
    openai_model: str = "gpt-4o-mini"
    filter_prompt: str = ""

    # Feishu
    feishu_webhooks: list[str] = field(default_factory=list)
    feishu_tipsy_webhooks: list[str] = field(default_factory=list)

    @classmethod
    def from_env(cls) -> "Config":
        """Load configuration from environment variables."""
        return cls(
            discord_tokens=_parse_list(os.getenv("DISCORD_TOKENS")),
            discord_channels=_parse_int_list(os.getenv("DISCORD_CHANNELS")),
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            openai_base_url=os.getenv("OPENAI_BASE_URL") or None,
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            filter_prompt=os.getenv("FILTER_PROMPT", ""),
            feishu_webhooks=_parse_list(os.getenv("FEISHU_WEBHOOKS")),
            feishu_tipsy_webhooks=_parse_list(os.getenv("FEISHU_TIPSY_WEBHOOKS")),
        )

    def validate(self) -> list[str]:
        """Validate configuration and return list of errors."""
        errors = []
        if not self.discord_tokens:
            errors.append("DISCORD_TOKENS is required")
        if not self.discord_channels:
            errors.append("DISCORD_CHANNELS is required")
        if not self.openai_api_key:
            errors.append("OPENAI_API_KEY is required")
        if not self.filter_prompt:
            errors.append("FILTER_PROMPT is required")
        if not self.feishu_webhooks:
            errors.append("FEISHU_WEBHOOKS is required")
        return errors


# Global config instance
config = Config.from_env()
