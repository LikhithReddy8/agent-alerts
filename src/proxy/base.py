"""Base proxy class for LLM providers."""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional
import httpx

from ..config import get_config, get_logger


class BaseProxy(ABC):
    """Abstract base class for LLM provider proxies."""
    
    def __init__(self):
        self.config = get_config()
        self.logger = get_logger()
        self._client: Optional[httpx.AsyncClient] = None
    
    @property
    def client(self) -> httpx.AsyncClient:
        """Lazy initialization of HTTP client."""
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=120.0)
        return self._client
    
    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Return the provider name."""
        pass
    
    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """Check if the provider is properly configured."""
        pass
    
    @abstractmethod
    async def forward_chat(
        self,
        body: Dict[str, Any],
        api_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Forward a chat completion request to the provider.
        
        Args:
            body: The request body
            api_key: Optional API key override (from client)
        
        Returns:
            Provider response as dict
        """
        pass
    
    async def close(self):
        """Close the HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None

