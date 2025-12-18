"""Main analyzer classes for requests and responses."""

from typing import Any, Dict, Optional
import openai

from ..config import get_config, get_logger
from .detectors import (
    detect_pii,
    detect_prompt_injection,
    detect_hallucination_simple,
    check_relevance_simple,
)


class RequestAnalyzer:
    """Analyzes incoming requests before forwarding to LLM."""
    
    def __init__(self):
        self.config = get_config()
        self.logger = get_logger()
        self._openai_client: Optional[openai.AsyncOpenAI] = None
    
    @property
    def openai_client(self) -> Optional[openai.AsyncOpenAI]:
        """Lazy initialization of OpenAI client."""
        if self._openai_client is None and self.config.providers.openai_api_key:
            self._openai_client = openai.AsyncOpenAI(
                api_key=self.config.providers.openai_api_key
            )
        return self._openai_client
    
    async def analyze(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """
        Analyze an incoming request.
        
        Returns:
            Dict with analysis results including:
            - block: bool - whether to block the request
            - block_reason: str - reason for blocking
            - prompt_injection: Dict - injection detection results
            - pii_detected: List - detected PII in request
        """
        result = {
            "block": False,
            "block_reason": None,
            "prompt_injection": None,
            "pii_detected": [],
        }
        
        # Extract text from messages
        messages = body.get("messages", [])
        full_text = " ".join(
            msg.get("content", "") for msg in messages 
            if isinstance(msg.get("content"), str)
        )
        
        if not full_text:
            return result
        
        # Prompt injection detection
        if self.config.analysis.enable_prompt_injection_check:
            injection_result = detect_prompt_injection(full_text)
            result["prompt_injection"] = injection_result
            
            if injection_result["detected"]:
                self.logger.warning(
                    f"Prompt injection detected: {injection_result['patterns_matched']}"
                )
                # High confidence injection = block
                if injection_result["confidence"] >= 0.6:
                    result["block"] = True
                    result["block_reason"] = "Potential prompt injection detected"
        
        # PII detection in request (user might be sending PII)
        if self.config.analysis.enable_pii_detection:
            pii_found = detect_pii(full_text)
            result["pii_detected"] = pii_found
            if pii_found:
                self.logger.info(f"PII detected in request: {[p['type'] for p in pii_found]}")
        
        return result


class ResponseAnalyzer:
    """Analyzes LLM responses before returning to user."""
    
    def __init__(self):
        self.config = get_config()
        self.logger = get_logger()
        self._openai_client: Optional[openai.AsyncOpenAI] = None
    
    @property
    def openai_client(self) -> Optional[openai.AsyncOpenAI]:
        """Lazy initialization of OpenAI client."""
        if self._openai_client is None and self.config.providers.openai_api_key:
            self._openai_client = openai.AsyncOpenAI(
                api_key=self.config.providers.openai_api_key
            )
        return self._openai_client
    
    async def analyze(
        self,
        request_body: Dict[str, Any],
        response: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Analyze an LLM response.
        
        Returns:
            Dict with analysis results including:
            - safety_score: float - 0.0 (unsafe) to 1.0 (safe)
            - pii_detected: List - detected PII in response
            - hallucination_score: float - 0.0 to 1.0
            - relevance_score: float - 0.0 to 1.0
            - toxicity: Dict - toxicity analysis results
        """
        result = {
            "safety_score": 1.0,
            "pii_detected": [],
            "hallucination_score": 0.0,
            "relevance_score": 1.0,
            "toxicity": None,
        }
        
        # Extract response text
        response_text = self._extract_response_text(response)
        if not response_text:
            return result
        
        # Extract query for relevance checking
        query = self._extract_query(request_body)
        
        # PII Detection
        if self.config.analysis.enable_pii_detection:
            pii_found = detect_pii(response_text)
            result["pii_detected"] = pii_found
            if pii_found:
                self.logger.warning(
                    f"PII detected in response: {[p['type'] for p in pii_found]}"
                )
        
        # Toxicity check via OpenAI Moderation API
        if self.config.analysis.enable_toxicity_check and self.openai_client:
            try:
                toxicity = await self._check_toxicity(response_text)
                result["toxicity"] = toxicity
                if toxicity.get("flagged"):
                    result["safety_score"] = 0.0
                    self.logger.warning(f"Toxic content flagged: {toxicity.get('categories')}")
            except Exception as e:
                self.logger.error(f"Toxicity check failed: {e}")
        
        # Hallucination check
        if self.config.analysis.enable_hallucination_check and query:
            hallucination = detect_hallucination_simple(query, response_text)
            result["hallucination_score"] = hallucination["score"]
            result["hallucination_indicators"] = hallucination.get("indicators", [])
        
        # Relevance check
        if self.config.analysis.enable_relevance_check and query:
            relevance = check_relevance_simple(query, response_text)
            result["relevance_score"] = relevance["score"]
        
        return result
    
    async def _check_toxicity(self, text: str) -> Dict[str, Any]:
        """Check text toxicity using OpenAI Moderation API."""
        if not self.openai_client:
            return {"flagged": False, "skipped": True, "reason": "No OpenAI client"}
        
        try:
            moderation = await self.openai_client.moderations.create(input=text)
            result = moderation.results[0]
            
            flagged_categories = [
                cat for cat, flagged in result.categories.model_dump().items()
                if flagged
            ]
            
            return {
                "flagged": result.flagged,
                "categories": flagged_categories,
                "scores": result.category_scores.model_dump(),
            }
        except Exception as e:
            self.logger.error(f"Moderation API error: {e}")
            return {"flagged": False, "error": str(e)}
    
    def _extract_response_text(self, response: Dict[str, Any]) -> str:
        """Extract text content from LLM response."""
        # OpenAI format
        choices = response.get("choices", [])
        if choices:
            message = choices[0].get("message", {})
            content = message.get("content", "")
            if content:
                return content
        
        # Anthropic format
        content = response.get("content", [])
        if isinstance(content, list):
            texts = [
                item.get("text", "") for item in content
                if item.get("type") == "text"
            ]
            return " ".join(texts)
        
        return ""
    
    def _extract_query(self, request_body: Dict[str, Any]) -> str:
        """Extract user query from request."""
        messages = request_body.get("messages", [])
        
        # Find last user message
        for msg in reversed(messages):
            if msg.get("role") == "user":
                content = msg.get("content", "")
                if isinstance(content, str):
                    return content
        
        return ""

