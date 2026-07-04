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


def _parse_bool(value: str | None, default: bool = False) -> bool:
    """Parse a boolean environment variable."""
    if value is None:
        return default
    return value.strip().casefold() in {"1", "true", "yes", "on"}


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

    # Database
    db_path: str = "./data/discord_spy.db"

    # Daily report
    report_model: str = "anthropic/claude-opus-4.6"
    report_api_key: str = ""
    report_base_url: str = ""
    report_hour: int = 9
    report_stream: bool = True
    report_stream_debounce: float = 2.0
    report_batch_size: int = 80
    report_output_dir: str = ""
    feishu_payload_max_bytes: int = 40_000
    report_prompt: str = (
        "从社区消息中识别以下关键信号并按重要程度排序：\n"
        "1. 产品 bug 和故障报告（尤其是影响多人的）\n"
        "2. 用户流失风险信号（抱怨、对比竞品、表达失望）\n"
        "3. 高价值功能请求和改进建议\n"
        "4. 竞品动态和市场变化\n"
        "5. 社区情绪趋势和用户满意度变化\n"
        "6. 值得关注的使用场景和用户故事"
    )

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
            db_path=os.getenv("DB_PATH", "./data/discord_spy.db"),
            report_model=os.getenv("REPORT_MODEL", "anthropic/claude-opus-4.6"),
            report_api_key=os.getenv("REPORT_API_KEY", ""),
            report_base_url=os.getenv("REPORT_BASE_URL", ""),
            report_hour=int(os.getenv("REPORT_HOUR", "9")),
            report_stream=_parse_bool(os.getenv("REPORT_STREAM"), default=True),
            report_stream_debounce=float(os.getenv("REPORT_STREAM_DEBOUNCE", "2.0")),
            report_batch_size=int(os.getenv("REPORT_BATCH_SIZE", "80")),
            report_output_dir=os.getenv("REPORT_OUTPUT_DIR", ""),
            feishu_payload_max_bytes=int(os.getenv("FEISHU_PAYLOAD_MAX_BYTES", "40000")),
            report_prompt=os.getenv("REPORT_PROMPT", "").strip() or cls.report_prompt,
        )

    def validate(self) -> list[str]:
        """Validate service configuration and return list of errors."""
        return self.validate_service()

    def validate_service(self) -> list[str]:
        """Validate configuration for the long-running Discord listener."""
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
        errors.extend(self.validate_report())
        return errors

    def validate_report(self) -> list[str]:
        """Validate configuration required to generate and deliver reports."""
        errors = []
        if not (self.report_api_key or self.openai_api_key):
            errors.append("REPORT_API_KEY or OPENAI_API_KEY is required")
        if not (0 <= self.report_hour <= 23):
            errors.append("REPORT_HOUR must be between 0 and 23")
        if self.report_batch_size < 0:
            errors.append("REPORT_BATCH_SIZE must be >= 0")
        if self.report_stream_debounce < 0:
            errors.append("REPORT_STREAM_DEBOUNCE must be >= 0")
        if not (self.feishu_webhooks or self.feishu_tipsy_webhooks):
            errors.append("FEISHU_WEBHOOKS or FEISHU_TIPSY_WEBHOOKS is required")
        if self.feishu_payload_max_bytes < 0:
            errors.append("FEISHU_PAYLOAD_MAX_BYTES must be >= 0")
        return errors


# Global config instance
config = Config.from_env()
