"""Slack notification sender - supports both webhook and bot token."""

from typing import Dict, Any, Optional, List
import httpx

from ..config import get_config, get_logger


class SlackSender:
    """Send alerts to Slack via webhook or bot token."""
    
    def __init__(self):
        self.config = get_config()
        self.logger = get_logger()
        self._client: Optional[httpx.AsyncClient] = None
    
    @property
    def client(self) -> httpx.AsyncClient:
        """Lazy initialization of HTTP client."""
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=10.0)
        return self._client
    
    @property
    def is_configured(self) -> bool:
        """Check if Slack is configured."""
        return self.config.slack.is_configured
    
    async def send(
        self,
        message: str,
        blocks: Optional[List[Dict[str, Any]]] = None,
        channel: Optional[str] = None,
    ) -> bool:
        """
        Send a message to Slack.
        
        Args:
            message: Plain text message (fallback)
            blocks: Slack Block Kit blocks for rich formatting
            channel: Override default channel (only works with bot token)
        
        Returns:
            True if sent successfully, False otherwise
        """
        if not self.is_configured:
            self.logger.debug("Slack not configured, skipping notification")
            return False
        
        try:
            if self.config.slack.webhook_url:
                return await self._send_via_webhook(message, blocks)
            elif self.config.slack.bot_token:
                return await self._send_via_bot(message, blocks, channel)
            return False
        except Exception as e:
            self.logger.error(f"Failed to send Slack message: {e}")
            return False
    
    async def _send_via_webhook(
        self,
        message: str,
        blocks: Optional[List[Dict[str, Any]]] = None,
    ) -> bool:
        """Send message via incoming webhook."""
        payload = {"text": message}
        if blocks:
            payload["blocks"] = blocks
        
        response = await self.client.post(
            self.config.slack.webhook_url,
            json=payload,
        )
        
        if response.status_code == 200:
            self.logger.debug("Slack webhook message sent successfully")
            return True
        else:
            self.logger.error(
                f"Slack webhook failed: {response.status_code} - {response.text}"
            )
            return False
    
    async def _send_via_bot(
        self,
        message: str,
        blocks: Optional[List[Dict[str, Any]]] = None,
        channel: Optional[str] = None,
    ) -> bool:
        """Send message via bot token (chat.postMessage API)."""
        target_channel = channel or self.config.slack.default_channel
        
        payload = {
            "channel": target_channel,
            "text": message,
        }
        if blocks:
            payload["blocks"] = blocks
        
        response = await self.client.post(
            "https://slack.com/api/chat.postMessage",
            headers={
                "Authorization": f"Bearer {self.config.slack.bot_token}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        
        data = response.json()
        if data.get("ok"):
            self.logger.debug(f"Slack bot message sent to {target_channel}")
            return True
        else:
            self.logger.error(f"Slack bot API error: {data.get('error')}")
            return False
    
    async def close(self):
        """Close the HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None


def build_alert_blocks(
    alert_type: str,
    severity: str,
    project_key: str,
    details: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """
    Build Slack Block Kit blocks for an alert.
    
    Returns:
        List of Slack blocks for rich message formatting.
    """
    severity_emoji = {
        "CRITICAL": "🚨",
        "HIGH": "🔴",
        "MEDIUM": "🟡",
        "LOW": "🔵",
    }.get(severity, "⚪")
    
    type_emoji = {
        "SAFETY_VIOLATION": "⛔",
        "PII_DETECTED": "🔒",
        "PROMPT_INJECTION": "💉",
        "HALLUCINATION": "🌀",
        "LOW_RELEVANCE": "📉",
        "HIGH_LATENCY": "🐢",
        "ERROR": "❌",
        "COST_ANOMALY": "💰",
    }.get(alert_type, "📢")
    
    blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"{severity_emoji} {alert_type.replace('_', ' ').title()}",
                "emoji": True,
            }
        },
        {
            "type": "section",
            "fields": [
                {
                    "type": "mrkdwn",
                    "text": f"*Severity:*\n{severity}",
                },
                {
                    "type": "mrkdwn",
                    "text": f"*Project:*\n`{project_key}`",
                },
            ]
        },
        {"type": "divider"},
    ]
    
    # Add details section
    detail_text = ""
    for key, value in details.items():
        if key not in ["request_id", "timestamp"]:
            if isinstance(value, (list, dict)):
                import json
                value = json.dumps(value, indent=2)[:200]
            detail_text += f"*{key}:* {value}\n"
    
    if detail_text:
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": detail_text[:3000],  # Slack limit
            }
        })
    
    # Add request ID if available
    if details.get("request_id"):
        blocks.append({
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": f"Request ID: `{details['request_id']}`",
                }
            ]
        })
    
    return blocks

