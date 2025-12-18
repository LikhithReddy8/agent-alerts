"""
Centralized configuration management.
All settings loaded from environment variables with sensible defaults.

SECURITY:
- API keys are never logged
- Admin endpoints require ADMIN_SECRET
- Keys are masked in all responses
"""

import os
import logging
import secrets
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from enum import Enum


class LogLevel(str, Enum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


def mask_key(key: Optional[str], visible_chars: int = 4) -> str:
    """Mask a secret key for safe display. Shows only last N chars."""
    if not key:
        return "(not set)"
    if len(key) <= visible_chars:
        return "*" * len(key)
    return "*" * (len(key) - visible_chars) + key[-visible_chars:]


@dataclass
class StorageConfig:
    """Storage configuration."""
    use_database: bool = False
    database_url: Optional[str] = None
    
    @classmethod
    def from_env(cls) -> "StorageConfig":
        return cls(
            use_database=os.getenv("USE_DATABASE", "false").lower() == "true",
            database_url=os.getenv("DATABASE_URL"),
        )


@dataclass
class AnalysisConfig:
    """Analysis feature toggles."""
    enable_toxicity_check: bool = True
    enable_pii_detection: bool = True
    enable_hallucination_check: bool = True
    enable_relevance_check: bool = True
    enable_prompt_injection_check: bool = True
    
    # Thresholds
    safety_block_threshold: float = 0.3
    hallucination_alert_threshold: float = 0.5
    relevance_alert_threshold: float = 0.3
    
    @classmethod
    def from_env(cls) -> "AnalysisConfig":
        return cls(
            enable_toxicity_check=os.getenv("ENABLE_TOXICITY_CHECK", "true").lower() == "true",
            enable_pii_detection=os.getenv("ENABLE_PII_DETECTION", "true").lower() == "true",
            enable_hallucination_check=os.getenv("ENABLE_HALLUCINATION_CHECK", "true").lower() == "true",
            enable_relevance_check=os.getenv("ENABLE_RELEVANCE_CHECK", "true").lower() == "true",
            enable_prompt_injection_check=os.getenv("ENABLE_PROMPT_INJECTION_CHECK", "true").lower() == "true",
            safety_block_threshold=float(os.getenv("SAFETY_BLOCK_THRESHOLD", "0.3")),
            hallucination_alert_threshold=float(os.getenv("HALLUCINATION_ALERT_THRESHOLD", "0.5")),
            relevance_alert_threshold=float(os.getenv("RELEVANCE_ALERT_THRESHOLD", "0.3")),
        )


@dataclass
class SlackConfig:
    """Slack notification configuration. Supports webhook OR bot token."""
    webhook_url: Optional[str] = None
    bot_token: Optional[str] = None
    default_channel: str = "#agent-alerts"
    
    @property
    def is_configured(self) -> bool:
        return bool(self.webhook_url or self.bot_token)
    
    def to_safe_dict(self) -> Dict[str, Any]:
        """Return config with masked secrets."""
        return {
            "webhook_url": mask_key(self.webhook_url),
            "bot_token": mask_key(self.bot_token),
            "default_channel": self.default_channel,
            "is_configured": self.is_configured,
        }
    
    @classmethod
    def from_env(cls) -> "SlackConfig":
        return cls(
            webhook_url=os.getenv("SLACK_WEBHOOK_URL"),
            bot_token=os.getenv("SLACK_BOT_TOKEN"),
            default_channel=os.getenv("SLACK_DEFAULT_CHANNEL", "#agent-alerts"),
        )


@dataclass
class ProviderConfig:
    """LLM provider configuration. Supports runtime updates."""
    openai_api_key: Optional[str] = None
    openai_base_url: str = "https://api.openai.com/v1"
    anthropic_api_key: Optional[str] = None
    anthropic_base_url: str = "https://api.anthropic.com/v1"
    
    def to_safe_dict(self) -> Dict[str, Any]:
        """Return config with masked secrets."""
        return {
            "openai_api_key": mask_key(self.openai_api_key),
            "openai_base_url": self.openai_base_url,
            "openai_configured": bool(self.openai_api_key),
            "anthropic_api_key": mask_key(self.anthropic_api_key),
            "anthropic_base_url": self.anthropic_base_url,
            "anthropic_configured": bool(self.anthropic_api_key),
        }
    
    @classmethod
    def from_env(cls) -> "ProviderConfig":
        return cls(
            openai_api_key=os.getenv("OPENAI_API_KEY"),
            openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
            anthropic_base_url=os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1"),
        )


@dataclass
class AppConfig:
    """Main application configuration."""
    host: str = "0.0.0.0"
    port: int = 8080
    log_level: LogLevel = LogLevel.INFO
    auto_create_projects: bool = True  # Any project key works
    dedup_window_seconds: int = 300  # 5 minutes
    
    # Admin authentication - REQUIRED for admin endpoints
    admin_secret: Optional[str] = None
    
    # Sub-configs
    storage: StorageConfig = field(default_factory=StorageConfig)
    analysis: AnalysisConfig = field(default_factory=AnalysisConfig)
    slack: SlackConfig = field(default_factory=SlackConfig)
    providers: ProviderConfig = field(default_factory=ProviderConfig)
    
    @classmethod
    def from_env(cls) -> "AppConfig":
        # Generate a random admin secret if not provided (for dev)
        admin_secret = os.getenv("ADMIN_SECRET")
        if not admin_secret:
            admin_secret = secrets.token_urlsafe(32)
        
        return cls(
            host=os.getenv("HOST", "0.0.0.0"),
            port=int(os.getenv("PORT", "8080")),
            log_level=LogLevel(os.getenv("LOG_LEVEL", "INFO").upper()),
            auto_create_projects=os.getenv("AUTO_CREATE_PROJECTS", "true").lower() == "true",
            dedup_window_seconds=int(os.getenv("DEDUP_WINDOW_SECONDS", "300")),
            admin_secret=admin_secret,
            storage=StorageConfig.from_env(),
            analysis=AnalysisConfig.from_env(),
            slack=SlackConfig.from_env(),
            providers=ProviderConfig.from_env(),
        )
    
    def to_safe_dict(self) -> Dict[str, Any]:
        """Return full config with all secrets masked."""
        return {
            "host": self.host,
            "port": self.port,
            "log_level": self.log_level.value,
            "auto_create_projects": self.auto_create_projects,
            "dedup_window_seconds": self.dedup_window_seconds,
            "storage": {
                "use_database": self.storage.use_database,
                "database_url": mask_key(self.storage.database_url),
            },
            "analysis": {
                "enable_toxicity_check": self.analysis.enable_toxicity_check,
                "enable_pii_detection": self.analysis.enable_pii_detection,
                "enable_hallucination_check": self.analysis.enable_hallucination_check,
                "enable_relevance_check": self.analysis.enable_relevance_check,
                "enable_prompt_injection_check": self.analysis.enable_prompt_injection_check,
                "safety_block_threshold": self.analysis.safety_block_threshold,
                "hallucination_alert_threshold": self.analysis.hallucination_alert_threshold,
                "relevance_alert_threshold": self.analysis.relevance_alert_threshold,
            },
            "slack": self.slack.to_safe_dict(),
            "providers": self.providers.to_safe_dict(),
        }
    
    def validate(self) -> List[str]:
        """Validate configuration. Returns list of warnings (not errors for MVP)."""
        warnings = []
        
        if self.analysis.enable_toxicity_check and not self.providers.openai_api_key:
            warnings.append("ENABLE_TOXICITY_CHECK=true but OPENAI_API_KEY not set. Toxicity check will be skipped.")
        
        if not self.slack.is_configured:
            warnings.append("No Slack configuration found. Alerts will only be logged.")
        
        if self.storage.use_database and not self.storage.database_url:
            warnings.append("USE_DATABASE=true but DATABASE_URL not set. Falling back to in-memory storage.")
        
        return warnings


class SecureFilter(logging.Filter):
    """Filter to prevent secrets from being logged."""
    
    SENSITIVE_PATTERNS = [
        "sk-",  # OpenAI keys
        "sk-ant-",  # Anthropic keys
        "xoxb-",  # Slack bot tokens
        "xoxp-",  # Slack user tokens
        "hooks.slack.com",  # Slack webhooks
    ]
    
    def filter(self, record: logging.LogRecord) -> bool:
        """Check and mask sensitive data in log messages."""
        if hasattr(record, 'msg') and isinstance(record.msg, str):
            for pattern in self.SENSITIVE_PATTERNS:
                if pattern in record.msg:
                    # Replace the sensitive part
                    record.msg = self._mask_sensitive(record.msg, pattern)
        return True
    
    def _mask_sensitive(self, msg: str, pattern: str) -> str:
        """Mask sensitive data in a message."""
        import re
        # Find anything that looks like a key/token after the pattern
        regex = re.escape(pattern) + r'[A-Za-z0-9_-]+'
        return re.sub(regex, f'{pattern}****REDACTED****', msg)


def setup_logging(config: AppConfig) -> logging.Logger:
    """Configure and return the application logger with security filter."""
    # Create logger
    logger = logging.getLogger("agent_alerts")
    logger.setLevel(config.log_level.value)
    
    # Remove existing handlers
    logger.handlers.clear()
    
    # Create handler with formatter
    handler = logging.StreamHandler()
    handler.setLevel(config.log_level.value)
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)
    
    # Add security filter to prevent key leakage
    handler.addFilter(SecureFilter())
    
    logger.addHandler(handler)
    
    return logger


# Global config instance - loaded once at startup
_config: Optional[AppConfig] = None
_logger: Optional[logging.Logger] = None


def get_config() -> AppConfig:
    """Get the global config instance."""
    global _config
    if _config is None:
        _config = AppConfig.from_env()
    return _config


def get_logger() -> logging.Logger:
    """Get the global logger instance."""
    global _logger
    if _logger is None:
        _logger = setup_logging(get_config())
    return _logger


def update_provider_key(provider: str, api_key: str) -> bool:
    """
    Update a provider API key at runtime.
    
    Args:
        provider: "openai" or "anthropic"
        api_key: The new API key
    
    Returns:
        True if updated successfully
    """
    config = get_config()
    logger = get_logger()
    
    if provider == "openai":
        config.providers.openai_api_key = api_key
        logger.info("OpenAI API key updated at runtime")
        return True
    elif provider == "anthropic":
        config.providers.anthropic_api_key = api_key
        logger.info("Anthropic API key updated at runtime")
        return True
    
    return False


def update_slack_config(webhook_url: Optional[str] = None, bot_token: Optional[str] = None) -> bool:
    """Update Slack configuration at runtime."""
    config = get_config()
    logger = get_logger()
    
    if webhook_url is not None:
        config.slack.webhook_url = webhook_url
        logger.info("Slack webhook URL updated at runtime")
    
    if bot_token is not None:
        config.slack.bot_token = bot_token
        logger.info("Slack bot token updated at runtime")
    
    return True
