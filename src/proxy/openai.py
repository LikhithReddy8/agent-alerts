"""OpenAI provider proxy."""

from typing import Any, Dict, Optional

from .base import BaseProxy


class OpenAIProxy(BaseProxy):
    """Proxy for OpenAI API."""
    
    @property
    def provider_name(self) -> str:
        return "openai"
    
    @property
    def is_configured(self) -> bool:
        return bool(self.config.providers.openai_api_key)
    
    async def forward_chat(
        self,
        body: Dict[str, Any],
        api_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Forward chat completion request to OpenAI."""
        # Use provided API key or fall back to configured one
        key = api_key or self.config.providers.openai_api_key
        
        if not key:
            raise ValueError("OpenAI API key not configured and not provided")
        
        url = f"{self.config.providers.openai_base_url}/chat/completions"
        
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }
        
        self.logger.debug(f"Forwarding to OpenAI: {body.get('model', 'unknown')}")
        
        response = await self.client.post(url, json=body, headers=headers)
        
        if response.status_code != 200:
            self.logger.error(
                f"OpenAI error: {response.status_code} - {response.text[:500]}"
            )
            return {
                "error": {
                    "message": response.text,
                    "status_code": response.status_code,
                    "provider": "openai",
                }
            }
        
        return response.json()

