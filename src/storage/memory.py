"""In-memory storage implementation."""

from typing import Any, Dict, List, Optional
from datetime import datetime, timedelta
from collections import defaultdict
import uuid

from .base import BaseStorage


class InMemoryStorage(BaseStorage):
    """In-memory storage using dictionaries. Good for development and testing."""
    
    def __init__(self):
        self._projects: Dict[str, Dict[str, Any]] = {}
        self._requests: Dict[str, Dict[str, Any]] = {}
        self._responses: Dict[str, Dict[str, Any]] = {}
        # Index for faster lookups
        self._project_requests: Dict[str, List[str]] = defaultdict(list)
    
    async def get_project(self, project_key: str) -> Optional[Dict[str, Any]]:
        return self._projects.get(project_key)
    
    async def create_project(self, project_key: str, config: Dict[str, Any]) -> Dict[str, Any]:
        project = {
            "id": str(uuid.uuid4()),
            "key": project_key,
            "created_at": datetime.utcnow().isoformat(),
            "config": config,
            "stats": {
                "total_requests": 0,
                "blocked_requests": 0,
                "alerts_triggered": 0,
            }
        }
        self._projects[project_key] = project
        return project
    
    async def update_project(self, project_key: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if project_key not in self._projects:
            return None
        self._projects[project_key].update(updates)
        return self._projects[project_key]
    
    async def log_request(
        self,
        project_key: str,
        request_id: str,
        provider: str,
        endpoint: str,
        body: Dict[str, Any],
        analysis: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        record = {
            "id": request_id,
            "project_key": project_key,
            "provider": provider,
            "endpoint": endpoint,
            "body": body,
            "analysis": analysis,
            "timestamp": datetime.utcnow().isoformat(),
        }
        self._requests[request_id] = record
        self._project_requests[project_key].append(request_id)
        
        # Update project stats
        if project_key in self._projects:
            self._projects[project_key]["stats"]["total_requests"] += 1
        
        return record
    
    async def log_response(
        self,
        request_id: str,
        response: Dict[str, Any],
        analysis: Optional[Dict[str, Any]] = None,
        blocked: bool = False,
        block_reason: Optional[str] = None,
        latency_ms: Optional[float] = None,
    ) -> Dict[str, Any]:
        record = {
            "request_id": request_id,
            "response": response,
            "analysis": analysis,
            "blocked": blocked,
            "block_reason": block_reason,
            "latency_ms": latency_ms,
            "timestamp": datetime.utcnow().isoformat(),
        }
        self._responses[request_id] = record
        
        # Update project stats if blocked
        if blocked:
            request = self._requests.get(request_id)
            if request and request["project_key"] in self._projects:
                self._projects[request["project_key"]]["stats"]["blocked_requests"] += 1
        
        return record
    
    async def get_project_metrics(
        self,
        project_key: str,
        since: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        if project_key not in self._projects:
            return {}
        
        project = self._projects[project_key]
        request_ids = self._project_requests.get(project_key, [])
        
        # Filter by time if specified
        if since:
            filtered_ids = []
            for rid in request_ids:
                req = self._requests.get(rid)
                if req and datetime.fromisoformat(req["timestamp"]) >= since:
                    filtered_ids.append(rid)
            request_ids = filtered_ids
        
        # Calculate metrics
        total_requests = len(request_ids)
        blocked = sum(
            1 for rid in request_ids 
            if rid in self._responses and self._responses[rid].get("blocked")
        )
        
        latencies = [
            self._responses[rid]["latency_ms"]
            for rid in request_ids
            if rid in self._responses and self._responses[rid].get("latency_ms")
        ]
        
        return {
            "project_key": project_key,
            "total_requests": total_requests,
            "blocked_requests": blocked,
            "block_rate": blocked / total_requests if total_requests > 0 else 0,
            "avg_latency_ms": sum(latencies) / len(latencies) if latencies else 0,
            "period_start": since.isoformat() if since else None,
            "period_end": datetime.utcnow().isoformat(),
        }
    
    async def get_recent_requests(
        self,
        project_key: str,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        request_ids = self._project_requests.get(project_key, [])
        recent_ids = request_ids[-limit:][::-1]  # Most recent first
        
        results = []
        for rid in recent_ids:
            req = self._requests.get(rid, {})
            resp = self._responses.get(rid, {})
            results.append({
                "request": req,
                "response": resp,
            })
        
        return results

