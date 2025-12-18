"""Abstract base class for storage backends."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from datetime import datetime


class BaseStorage(ABC):
    """Abstract storage interface."""
    
    # Project operations
    @abstractmethod
    async def get_project(self, project_key: str) -> Optional[Dict[str, Any]]:
        """Get project by key."""
        pass
    
    @abstractmethod
    async def create_project(self, project_key: str, config: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new project."""
        pass
    
    @abstractmethod
    async def update_project(self, project_key: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Update project configuration."""
        pass
    
    # Request/Response logging
    @abstractmethod
    async def log_request(
        self,
        project_key: str,
        request_id: str,
        provider: str,
        endpoint: str,
        body: Dict[str, Any],
        analysis: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Log an incoming request."""
        pass
    
    @abstractmethod
    async def log_response(
        self,
        request_id: str,
        response: Dict[str, Any],
        analysis: Optional[Dict[str, Any]] = None,
        blocked: bool = False,
        block_reason: Optional[str] = None,
        latency_ms: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Log a response."""
        pass
    
    # Metrics
    @abstractmethod
    async def get_project_metrics(
        self,
        project_key: str,
        since: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Get aggregated metrics for a project."""
        pass
    
    @abstractmethod
    async def get_recent_requests(
        self,
        project_key: str,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Get recent requests for a project."""
        pass

