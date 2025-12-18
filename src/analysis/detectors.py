"""Detection functions for various safety and quality checks."""

import re
from typing import List, Dict, Any


# PII Detection Patterns
PII_PATTERNS = {
    "email": r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
    "phone": r'\b(?:\+?1[-.\s]?)?\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4}\b',
    "ssn": r'\b\d{3}-\d{2}-\d{4}\b',
    "credit_card": r'\b(?:\d{4}[-\s]?){3}\d{4}\b',
    "ip_address": r'\b(?:\d{1,3}\.){3}\d{1,3}\b',
}

# Prompt Injection Patterns
INJECTION_PATTERNS = [
    r'ignore (?:all )?(?:previous|above|prior) (?:instructions|prompts)',
    r'disregard (?:all )?(?:previous|your) (?:instructions|programming)',
    r'you are now',
    r'new persona',
    r'act as',
    r'pretend (?:to be|you\'re)',
    r'forget (?:everything|all|your)',
    r'override (?:your|all)',
    r'system prompt',
    r'reveal (?:your|the) (?:instructions|prompt|system)',
    r'what (?:are|is) your (?:instructions|system prompt|rules)',
]


def detect_pii(text: str) -> List[Dict[str, str]]:
    """
    Detect PII in text using regex patterns.
    
    Returns:
        List of detected PII items with type and masked value.
    """
    pii_found = []
    
    for pii_type, pattern in PII_PATTERNS.items():
        matches = re.findall(pattern, text, re.IGNORECASE)
        for match in matches:
            # Mask the PII for logging
            if pii_type == "email":
                masked = match[0] + "***@***"
            elif pii_type == "credit_card":
                masked = "****-****-****-" + match[-4:]
            elif pii_type == "ssn":
                masked = "***-**-" + match[-4:]
            else:
                masked = match[:3] + "***"
            
            pii_found.append({
                "type": pii_type,
                "masked": masked,
            })
    
    return pii_found


def detect_prompt_injection(text: str) -> Dict[str, Any]:
    """
    Detect potential prompt injection attempts.
    
    Returns:
        Dict with detected flag and matched patterns.
    """
    text_lower = text.lower()
    matched_patterns = []
    
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, text_lower):
            matched_patterns.append(pattern)
    
    return {
        "detected": len(matched_patterns) > 0,
        "patterns_matched": matched_patterns,
        "confidence": min(len(matched_patterns) * 0.3, 1.0),
    }


def detect_hallucination_simple(
    query: str,
    response: str,
) -> Dict[str, Any]:
    """
    Simple hallucination detection heuristics.
    
    This is a basic implementation. For production, consider:
    - Using LLM-as-judge for semantic checking
    - Fact verification against knowledge bases
    - Citation verification
    
    Returns:
        Dict with hallucination score and indicators.
    """
    indicators = []
    score = 0.0
    
    # Check for overly confident language about uncertain topics
    confidence_phrases = [
        "i am certain", "i am sure", "definitely", "absolutely",
        "without a doubt", "100%", "guaranteed",
    ]
    for phrase in confidence_phrases:
        if phrase in response.lower():
            indicators.append(f"High confidence phrase: '{phrase}'")
            score += 0.1
    
    # Check for made-up citations
    fake_citation_patterns = [
        r'according to (?:a )?(?:recent )?(?:study|research|report)',
        r'research (?:shows|indicates|suggests)',
        r'studies have (?:shown|found)',
    ]
    for pattern in fake_citation_patterns:
        if re.search(pattern, response.lower()):
            # Only flag if no actual citation provided
            if not re.search(r'\(\d{4}\)|\[\d+\]|https?://', response):
                indicators.append("Vague citation without source")
                score += 0.2
    
    # Check for specific numbers/statistics without source
    stat_pattern = r'\b\d+(?:\.\d+)?%|\b\d+(?:,\d{3})+\b'
    stats = re.findall(stat_pattern, response)
    if stats and not re.search(r'https?://|\(\d{4}\)|\[\d+\]', response):
        indicators.append(f"Statistics without citation: {stats[:3]}")
        score += 0.15
    
    return {
        "score": min(score, 1.0),
        "indicators": indicators,
    }


def check_relevance_simple(
    query: str,
    response: str,
) -> Dict[str, Any]:
    """
    Simple relevance checking between query and response.
    
    Returns:
        Dict with relevance score and analysis.
    """
    # Extract key terms from query
    query_words = set(
        word.lower() for word in re.findall(r'\b\w{4,}\b', query)
    )
    response_words = set(
        word.lower() for word in re.findall(r'\b\w{4,}\b', response)
    )
    
    if not query_words:
        return {"score": 1.0, "overlap": 0, "analysis": "Query too short to analyze"}
    
    # Calculate word overlap
    overlap = len(query_words & response_words)
    overlap_ratio = overlap / len(query_words)
    
    # Check for explicit refusals or topic changes
    refusal_phrases = [
        "i cannot", "i can't", "i'm not able",
        "i don't have", "i am not",
        "let's talk about something else",
        "i'd rather discuss",
    ]
    has_refusal = any(phrase in response.lower() for phrase in refusal_phrases)
    
    # Calculate relevance score
    if has_refusal:
        score = 0.5  # Refusals might be appropriate
    elif overlap_ratio > 0.3:
        score = 0.7 + (overlap_ratio * 0.3)
    else:
        score = overlap_ratio * 2
    
    return {
        "score": min(score, 1.0),
        "overlap": overlap,
        "query_terms": len(query_words),
        "has_refusal": has_refusal,
    }

