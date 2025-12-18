"""Anthropic provider proxy."""

from typing import Any, Dict, Optional

from .base import BaseProxy


class AnthropicProxy(BaseProxy):
    """Proxy for Anthropic API."""
    
    @property
    def provider_name(self) -> str:
        return "anthropic"
    
    @property
    def is_configured(self) -> bool:
        return bool(self.config.providers.anthropic_api_key)
    
    async def forward_chat(
        self,
        body: Dict[str, Any],
        api_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Forward messages request to Anthropic."""
        # Use provided API key or fall back to configured one
        key = api_key or self.config.providers.anthropic_api_key
        
        if not key:
            raise ValueError("Anthropic API key not configured and not provided")
        
        url = f"{self.config.providers.anthropic_base_url}/messages"
        
        headers = {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        
        # Transform OpenAI format to Anthropic if needed
        transformed_body = self._transform_request(body)
        
        self.logger.debug(f"Forwarding to Anthropic: {transformed_body.get('model', 'unknown')}")
        
        response = await self.client.post(url, json=transformed_body, headers=headers)
        
        if response.status_code != 200:
            self.logger.error(
                f"Anthropic error: {response.status_code} - {response.text[:500]}"
            )
            return {
                "error": {
                    "message": response.text,
                    "status_code": response.status_code,
                    "provider": "anthropic",
                }
            }
        
        result = response.json()
        
        # Optionally transform response to OpenAI format for consistency
        # return self._transform_response(result)
        return result
    
    def _transform_request(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform request from OpenAI format to Anthropic format if needed.
        
        OpenAI format:
        {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "Hello"}],
            "max_tokens": 100
        }
        
        Anthropic format:
        {
            "model": "claude-3-opus-20240229",
            "messages": [{"role": "user", "content": "Hello"}],
            "max_tokens": 100
        }
        """
        # If already in Anthropic format (has anthropic model), return as-is
        model = body.get("model", "")
        if "claude" in model.lower():
            # Already Anthropic format
            transformed = dict(body)
            
            # Anthropic requires max_tokens
            if "max_tokens" not in transformed:
                transformed["max_tokens"] = 4096
            
            # Extract system message if present
            messages = transformed.get("messages", [])
            system_messages = [m for m in messages if m.get("role") == "system"]
            non_system_messages = [m for m in messages if m.get("role") != "system"]
            
            if system_messages:
                # Combine system messages
                system_text = " ".join(
                    m.get("content", "") for m in system_messages
                    if isinstance(m.get("content"), str)
                )
                transformed["system"] = system_text
                transformed["messages"] = non_system_messages
            
            return transformed
        
        # OpenAI to Anthropic model mapping (basic)
        model_map = {
            "gpt-4": "claude-3-opus-20240229",
            "gpt-4-turbo": "claude-3-opus-20240229",
            "gpt-3.5-turbo": "claude-3-haiku-20240307",
        }
        
        transformed = dict(body)
        transformed["model"] = model_map.get(model, "claude-3-sonnet-20240229")
        
        # Anthropic requires max_tokens
        if "max_tokens" not in transformed:
            transformed["max_tokens"] = 4096
        
        # Extract system message
        messages = transformed.get("messages", [])
        system_messages = [m for m in messages if m.get("role") == "system"]
        non_system_messages = [m for m in messages if m.get("role") != "system"]
        
        if system_messages:
            system_text = " ".join(
                m.get("content", "") for m in system_messages
                if isinstance(m.get("content"), str)
            )
            transformed["system"] = system_text
            transformed["messages"] = non_system_messages
        
        # Remove OpenAI-specific fields
        for field in ["frequency_penalty", "presence_penalty", "logprobs", "top_logprobs", "n"]:
            transformed.pop(field, None)
        
        return transformed
    
    def _transform_response(self, response: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform Anthropic response to OpenAI format for consistency.
        
        This is optional - can return native format instead.
        """
        # For now, return native Anthropic format
        # Consumers need to handle both formats
        return response

