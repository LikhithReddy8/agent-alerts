"""Alert manager - handles alert creation, deduplication, and delivery."""

from typing import Dict, Any, Optional
from datetime import datetime
from enum import Enum
import uuid
import hashlib

from ..config import get_config, get_logger
from .slack import SlackSender, build_alert_blocks


class AlertSeverity(str, Enum):
    CRITICAL = "CRITICAL"  # Immediate action required
    HIGH = "HIGH"          # Action required soon
    MEDIUM = "MEDIUM"      # Should investigate
    LOW = "LOW"            # Informational


class AlertType(str, Enum):
    SAFETY_VIOLATION = "SAFETY_VIOLATION"
    PII_DETECTED = "PII_DETECTED"
    PROMPT_INJECTION = "PROMPT_INJECTION"
    HALLUCINATION = "HALLUCINATION"
    LOW_RELEVANCE = "LOW_RELEVANCE"
    HIGH_LATENCY = "HIGH_LATENCY"
    ERROR = "ERROR"
    COST_ANOMALY = "COST_ANOMALY"


# Default severity mapping
DEFAULT_SEVERITIES = {
    AlertType.SAFETY_VIOLATION: AlertSeverity.CRITICAL,
    AlertType.PII_DETECTED: AlertSeverity.CRITICAL,
    AlertType.PROMPT_INJECTION: AlertSeverity.HIGH,
    AlertType.HALLUCINATION: AlertSeverity.MEDIUM,
    AlertType.LOW_RELEVANCE: AlertSeverity.LOW,
    AlertType.HIGH_LATENCY: AlertSeverity.MEDIUM,
    AlertType.ERROR: AlertSeverity.HIGH,
    AlertType.COST_ANOMALY: AlertSeverity.HIGH,
}


class AlertManager:
    """
    Manages alert lifecycle:
    - Creation with deduplication
    - Severity classification
    - Delivery to configured channels (Slack)
    - In-memory alert storage (separate from main storage)
    """
    
    def __init__(self):
        self.config = get_config()
        self.logger = get_logger()
        self.slack = SlackSender()
        
        # In-memory alert storage (separate from request/response storage)
        self._alerts: Dict[str, Dict[str, Any]] = {}
        
        # Deduplication cache: hash -> last_sent_time
        self._dedup_cache: Dict[str, datetime] = {}
    
    async def send_alert(
        self,
        project_key: str,
        alert_type: AlertType,
        details: Dict[str, Any],
        severity: Optional[AlertSeverity] = None,
        request_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Create and send an alert.
        
        Args:
            project_key: The project this alert belongs to
            alert_type: Type of alert (determines default severity)
            details: Alert details/context
            severity: Override default severity
            request_id: Associated request ID
        
        Returns:
            Alert object if sent, None if deduplicated/skipped
        """
        # Determine severity
        if severity is None:
            severity = DEFAULT_SEVERITIES.get(alert_type, AlertSeverity.MEDIUM)
        
        # Check deduplication
        dedup_key = self._generate_dedup_key(project_key, alert_type, details)
        if self._is_duplicate(dedup_key):
            self.logger.debug(f"Alert deduplicated: {alert_type} for {project_key}")
            return None
        
        # Create alert object
        alert = {
            "id": str(uuid.uuid4()),
            "project_key": project_key,
            "type": alert_type.value,
            "severity": severity.value,
            "details": details,
            "request_id": request_id,
            "timestamp": datetime.utcnow().isoformat(),
            "delivered": False,
        }
        
        # Store alert
        self._alerts[alert["id"]] = alert
        
        # Log alert
        self.logger.warning(
            f"ALERT [{severity.value}] {alert_type.value} | "
            f"Project: {project_key} | Details: {details}"
        )
        
        # Send to Slack
        if self.slack.is_configured:
            try:
                blocks = build_alert_blocks(
                    alert_type=alert_type.value,
                    severity=severity.value,
                    project_key=project_key,
                    details={**details, "request_id": request_id},
                )
                
                message = f"[{severity.value}] {alert_type.value} in {project_key}"
                success = await self.slack.send(message=message, blocks=blocks)
                alert["delivered"] = success
                
            except Exception as e:
                self.logger.error(f"Failed to send Slack alert: {e}")
        
        # Update dedup cache
        self._dedup_cache[dedup_key] = datetime.utcnow()
        
        return alert
    
    def _generate_dedup_key(
        self,
        project_key: str,
        alert_type: AlertType,
        details: Dict[str, Any],
    ) -> str:
        """Generate a deduplication key for the alert."""
        # Create a stable hash from key fields
        key_parts = [
            project_key,
            alert_type.value,
            # Include certain detail fields for dedup
            str(details.get("block_reason", "")),
            str(details.get("pii_types", "")),
        ]
        key_string = "|".join(key_parts)
        return hashlib.md5(key_string.encode()).hexdigest()
    
    def _is_duplicate(self, dedup_key: str) -> bool:
        """Check if this alert was recently sent."""
        if dedup_key not in self._dedup_cache:
            return False
        
        last_sent = self._dedup_cache[dedup_key]
        window = self.config.dedup_window_seconds
        
        return (datetime.utcnow() - last_sent).total_seconds() < window
    
    def get_recent_alerts(
        self,
        project_key: Optional[str] = None,
        limit: int = 100,
    ) -> list:
        """Get recent alerts, optionally filtered by project."""
        alerts = list(self._alerts.values())
        
        if project_key:
            alerts = [a for a in alerts if a["project_key"] == project_key]
        
        # Sort by timestamp descending
        alerts.sort(key=lambda a: a["timestamp"], reverse=True)
        
        return alerts[:limit]
    
    def get_alert_counts(self, project_key: Optional[str] = None) -> Dict[str, int]:
        """Get alert counts by type."""
        alerts = self._alerts.values()
        
        if project_key:
            alerts = [a for a in alerts if a["project_key"] == project_key]
        
        counts: Dict[str, int] = {}
        for alert in alerts:
            alert_type = alert["type"]
            counts[alert_type] = counts.get(alert_type, 0) + 1
        
        return counts
    
    async def close(self):
        """Cleanup resources."""
        await self.slack.close()

