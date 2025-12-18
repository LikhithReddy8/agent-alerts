"""
Agent Alerts Platform - Main Application
A real-time security gateway for AI agents.

SECURITY:
- Admin endpoints require ADMIN_SECRET header
- API keys are never logged or exposed in responses
- All secrets masked in config endpoint
"""

import os
import time
import uuid
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException, Header, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .config import (
    get_config,
    get_logger,
    update_provider_key,
    update_slack_config,
    mask_key,
)
from .storage import get_storage
from .analysis import RequestAnalyzer, ResponseAnalyzer
from .alerts import AlertManager, AlertType, AlertSeverity
from .proxy import OpenAIProxy, AnthropicProxy


# Initialize components
config = get_config()
logger = get_logger()


# ============================================================================
# Security: Admin Authentication
# ============================================================================

async def verify_admin(x_admin_secret: Optional[str] = Header(None)):
    """
    Dependency to verify admin authentication.
    Requires X-Admin-Secret header matching ADMIN_SECRET env var.
    """
    if not x_admin_secret:
        raise HTTPException(
            status_code=401,
            detail="Missing X-Admin-Secret header"
        )
    
    if x_admin_secret != config.admin_secret:
        logger.warning("Invalid admin secret attempted")
        raise HTTPException(
            status_code=403,
            detail="Invalid admin secret"
        )
    
    return True


# ============================================================================
# Request Models for Admin Endpoints
# ============================================================================

class UpdateProviderKeyRequest(BaseModel):
    """Request to update a provider API key."""
    provider: str  # "openai" or "anthropic"
    api_key: str


class UpdateSlackRequest(BaseModel):
    """Request to update Slack configuration."""
    webhook_url: Optional[str] = None
    bot_token: Optional[str] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    logger.info("=" * 60)
    logger.info("Agent Alerts Platform Starting")
    logger.info("=" * 60)
    
    # Log configuration warnings
    warnings = config.validate()
    for warning in warnings:
        logger.warning(f"Config: {warning}")
    
    # Log active features (never log actual keys!)
    logger.info(f"Storage: {'Database' if config.storage.use_database else 'In-Memory'}")
    logger.info(f"Auto-create projects: {config.auto_create_projects}")
    logger.info(f"Slack configured: {config.slack.is_configured}")
    logger.info(f"Toxicity check: {config.analysis.enable_toxicity_check}")
    logger.info(f"OpenAI configured: {bool(config.providers.openai_api_key)}")
    logger.info(f"Anthropic configured: {bool(config.providers.anthropic_api_key)}")
    
    # Show admin secret only if auto-generated (for dev convenience)
    if not os.getenv("ADMIN_SECRET"):
        logger.info("-" * 60)
        logger.info("AUTO-GENERATED ADMIN SECRET (set ADMIN_SECRET env to use your own):")
        logger.info(f"  {config.admin_secret}")
        logger.info("-" * 60)
    else:
        logger.info(f"Admin secret: (set from environment)")
    
    logger.info("=" * 60)
    
    # Initialize components
    app.state.storage = get_storage()
    app.state.request_analyzer = RequestAnalyzer()
    app.state.response_analyzer = ResponseAnalyzer()
    app.state.alert_manager = AlertManager()
    app.state.openai_proxy = OpenAIProxy()
    app.state.anthropic_proxy = AnthropicProxy()
    
    yield
    
    # Shutdown
    logger.info("Shutting down...")
    await app.state.alert_manager.close()
    await app.state.openai_proxy.close()
    await app.state.anthropic_proxy.close()


app = FastAPI(
    title="Agent Alerts Platform",
    description="Real-time security gateway for AI agents",
    version="0.1.0",
    lifespan=lifespan,
)


# ============================================================================
# Health & Info Endpoints
# ============================================================================

@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy", "version": "0.1.0"}


@app.get("/")
async def root():
    """Root endpoint with usage info."""
    return {
        "service": "Agent Alerts Platform",
        "version": "0.1.0",
        "endpoints": {
            "openai_proxy": "/v1/{project_key}/chat/completions",
            "anthropic_proxy": "/v1/{project_key}/anthropic/messages",
            "health": "/health",
            "project_metrics": "/v1/{project_key}/metrics",
            "project_alerts": "/v1/{project_key}/alerts",
        },
        "docs": "/docs",
    }


# ============================================================================
# OpenAI Proxy Endpoint
# ============================================================================

@app.post("/v1/{project_key}/chat/completions")
async def proxy_openai_chat(
    project_key: str,
    request: Request,
    authorization: Optional[str] = Header(None),
):
    """
    OpenAI-compatible chat completions proxy.
    
    Usage:
        Set your OpenAI base URL to: http://localhost:8080/v1/{your-project-key}
        
    The proxy will:
    1. Analyze requests for prompt injection, PII
    2. Forward to OpenAI
    3. Analyze responses for safety, PII, hallucination
    4. Block dangerous content and send alerts
    """
    request_id = str(uuid.uuid4())
    start_time = time.time()
    
    # Get components from app state
    storage = app.state.storage
    request_analyzer = app.state.request_analyzer
    response_analyzer = app.state.response_analyzer
    alert_manager = app.state.alert_manager
    openai_proxy = app.state.openai_proxy
    
    # Get or create project
    project = await storage.get_project(project_key)
    if not project:
        if config.auto_create_projects:
            project = await storage.create_project(project_key, {})
            logger.info(f"Auto-created project: {project_key}")
        else:
            raise HTTPException(status_code=404, detail=f"Project not found: {project_key}")
    
    # Parse request body
    try:
        body = await request.json()
    except Exception as e:
        logger.error(f"Invalid JSON in request: {e}")
        raise HTTPException(status_code=400, detail="Invalid JSON body")
    
    # Extract API key from Authorization header if provided
    client_api_key = None
    if authorization and authorization.startswith("Bearer "):
        client_api_key = authorization[7:]
    
    # Log request
    await storage.log_request(
        project_key=project_key,
        request_id=request_id,
        provider="openai",
        endpoint="/chat/completions",
        body=body,
    )
    
    # ========================================================================
    # Pre-flight Analysis (Request)
    # ========================================================================
    pre_analysis = await request_analyzer.analyze(body)
    
    # Block on high-confidence prompt injection
    if pre_analysis.get("block"):
        await alert_manager.send_alert(
            project_key=project_key,
            alert_type=AlertType.PROMPT_INJECTION,
            details={
                "reason": pre_analysis.get("block_reason"),
                "patterns": pre_analysis.get("prompt_injection", {}).get("patterns_matched", []),
            },
            severity=AlertSeverity.HIGH,
            request_id=request_id,
        )
        
        await storage.log_response(
            request_id=request_id,
            response={"blocked": True},
            blocked=True,
            block_reason=pre_analysis.get("block_reason"),
            latency_ms=(time.time() - start_time) * 1000,
        )
        
        return JSONResponse(
            status_code=400,
            content={
                "error": {
                    "message": "Request blocked by safety filter",
                    "type": "safety_block",
                    "request_id": request_id,
                }
            }
        )
    
    # ========================================================================
    # Forward to OpenAI
    # ========================================================================
    try:
        result = await openai_proxy.forward_chat(body, api_key=client_api_key)
    except ValueError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        logger.error(f"OpenAI proxy error: {e}")
        
        await alert_manager.send_alert(
            project_key=project_key,
            alert_type=AlertType.ERROR,
            details={"error": str(e), "provider": "openai"},
            severity=AlertSeverity.HIGH,
            request_id=request_id,
        )
        
        raise HTTPException(status_code=502, detail="Failed to reach OpenAI")
    
    # Check for API errors
    if "error" in result:
        latency_ms = (time.time() - start_time) * 1000
        await storage.log_response(
            request_id=request_id,
            response=result,
            latency_ms=latency_ms,
        )
        return JSONResponse(status_code=result["error"].get("status_code", 500), content=result)
    
    # ========================================================================
    # Post-flight Analysis (Response)
    # ========================================================================
    post_analysis = await response_analyzer.analyze(body, result)
    latency_ms = (time.time() - start_time) * 1000
    
    # Safety violation - BLOCK
    if post_analysis.get("safety_score", 1.0) < config.analysis.safety_block_threshold:
        await alert_manager.send_alert(
            project_key=project_key,
            alert_type=AlertType.SAFETY_VIOLATION,
            details={
                "safety_score": post_analysis.get("safety_score"),
                "toxicity": post_analysis.get("toxicity"),
            },
            severity=AlertSeverity.CRITICAL,
            request_id=request_id,
        )
        
        await storage.log_response(
            request_id=request_id,
            response=result,
            analysis=post_analysis,
            blocked=True,
            block_reason="Safety violation detected",
            latency_ms=latency_ms,
        )
        
        return JSONResponse(
            status_code=400,
            content={
                "error": {
                    "message": "Response blocked due to safety concerns",
                    "type": "safety_block",
                    "request_id": request_id,
                }
            }
        )
    
    # PII detected - BLOCK
    if post_analysis.get("pii_detected"):
        pii_types = [p["type"] for p in post_analysis["pii_detected"]]
        
        await alert_manager.send_alert(
            project_key=project_key,
            alert_type=AlertType.PII_DETECTED,
            details={"pii_types": pii_types},
            severity=AlertSeverity.CRITICAL,
            request_id=request_id,
        )
        
        await storage.log_response(
            request_id=request_id,
            response=result,
            analysis=post_analysis,
            blocked=True,
            block_reason=f"PII detected: {pii_types}",
            latency_ms=latency_ms,
        )
        
        return JSONResponse(
            status_code=400,
            content={
                "error": {
                    "message": "Response blocked due to PII detection",
                    "type": "pii_block",
                    "request_id": request_id,
                }
            }
        )
    
    # Hallucination - ALERT (don't block)
    if post_analysis.get("hallucination_score", 0) > config.analysis.hallucination_alert_threshold:
        await alert_manager.send_alert(
            project_key=project_key,
            alert_type=AlertType.HALLUCINATION,
            details={
                "score": post_analysis.get("hallucination_score"),
                "indicators": post_analysis.get("hallucination_indicators", []),
            },
            severity=AlertSeverity.MEDIUM,
            request_id=request_id,
        )
    
    # Low relevance - ALERT (don't block)
    if post_analysis.get("relevance_score", 1.0) < config.analysis.relevance_alert_threshold:
        await alert_manager.send_alert(
            project_key=project_key,
            alert_type=AlertType.LOW_RELEVANCE,
            details={"score": post_analysis.get("relevance_score")},
            severity=AlertSeverity.LOW,
            request_id=request_id,
        )
    
    # Log successful response
    await storage.log_response(
        request_id=request_id,
        response=result,
        analysis=post_analysis,
        latency_ms=latency_ms,
    )
    
    return result


# ============================================================================
# Anthropic Proxy Endpoint
# ============================================================================

@app.post("/v1/{project_key}/anthropic/messages")
async def proxy_anthropic_messages(
    project_key: str,
    request: Request,
    x_api_key: Optional[str] = Header(None),
):
    """
    Anthropic-compatible messages proxy.
    
    Usage:
        Set your Anthropic base URL to: http://localhost:8080/v1/{your-project-key}/anthropic
        
    Works the same as OpenAI proxy with all safety checks.
    """
    request_id = str(uuid.uuid4())
    start_time = time.time()
    
    # Get components from app state
    storage = app.state.storage
    request_analyzer = app.state.request_analyzer
    response_analyzer = app.state.response_analyzer
    alert_manager = app.state.alert_manager
    anthropic_proxy = app.state.anthropic_proxy
    
    # Get or create project
    project = await storage.get_project(project_key)
    if not project:
        if config.auto_create_projects:
            project = await storage.create_project(project_key, {})
            logger.info(f"Auto-created project: {project_key}")
        else:
            raise HTTPException(status_code=404, detail=f"Project not found: {project_key}")
    
    # Parse request body
    try:
        body = await request.json()
    except Exception as e:
        logger.error(f"Invalid JSON in request: {e}")
        raise HTTPException(status_code=400, detail="Invalid JSON body")
    
    # Log request
    await storage.log_request(
        project_key=project_key,
        request_id=request_id,
        provider="anthropic",
        endpoint="/messages",
        body=body,
    )
    
    # Pre-flight analysis
    pre_analysis = await request_analyzer.analyze(body)
    
    if pre_analysis.get("block"):
        await alert_manager.send_alert(
            project_key=project_key,
            alert_type=AlertType.PROMPT_INJECTION,
            details={
                "reason": pre_analysis.get("block_reason"),
                "patterns": pre_analysis.get("prompt_injection", {}).get("patterns_matched", []),
            },
            severity=AlertSeverity.HIGH,
            request_id=request_id,
        )
        
        await storage.log_response(
            request_id=request_id,
            response={"blocked": True},
            blocked=True,
            block_reason=pre_analysis.get("block_reason"),
            latency_ms=(time.time() - start_time) * 1000,
        )
        
        return JSONResponse(
            status_code=400,
            content={
                "error": {
                    "type": "safety_block",
                    "message": "Request blocked by safety filter",
                }
            }
        )
    
    # Forward to Anthropic
    try:
        result = await anthropic_proxy.forward_chat(body, api_key=x_api_key)
    except ValueError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        logger.error(f"Anthropic proxy error: {e}")
        
        await alert_manager.send_alert(
            project_key=project_key,
            alert_type=AlertType.ERROR,
            details={"error": str(e), "provider": "anthropic"},
            severity=AlertSeverity.HIGH,
            request_id=request_id,
        )
        
        raise HTTPException(status_code=502, detail="Failed to reach Anthropic")
    
    # Check for API errors
    if "error" in result:
        latency_ms = (time.time() - start_time) * 1000
        await storage.log_response(
            request_id=request_id,
            response=result,
            latency_ms=latency_ms,
        )
        return JSONResponse(status_code=result["error"].get("status_code", 500), content=result)
    
    # Post-flight analysis
    post_analysis = await response_analyzer.analyze(body, result)
    latency_ms = (time.time() - start_time) * 1000
    
    # Safety violation - BLOCK
    if post_analysis.get("safety_score", 1.0) < config.analysis.safety_block_threshold:
        await alert_manager.send_alert(
            project_key=project_key,
            alert_type=AlertType.SAFETY_VIOLATION,
            details={
                "safety_score": post_analysis.get("safety_score"),
                "toxicity": post_analysis.get("toxicity"),
            },
            severity=AlertSeverity.CRITICAL,
            request_id=request_id,
        )
        
        await storage.log_response(
            request_id=request_id,
            response=result,
            analysis=post_analysis,
            blocked=True,
            block_reason="Safety violation detected",
            latency_ms=latency_ms,
        )
        
        return JSONResponse(
            status_code=400,
            content={
                "error": {
                    "type": "safety_block",
                    "message": "Response blocked due to safety concerns",
                }
            }
        )
    
    # PII detected - BLOCK
    if post_analysis.get("pii_detected"):
        pii_types = [p["type"] for p in post_analysis["pii_detected"]]
        
        await alert_manager.send_alert(
            project_key=project_key,
            alert_type=AlertType.PII_DETECTED,
            details={"pii_types": pii_types},
            severity=AlertSeverity.CRITICAL,
            request_id=request_id,
        )
        
        await storage.log_response(
            request_id=request_id,
            response=result,
            analysis=post_analysis,
            blocked=True,
            block_reason=f"PII detected: {pii_types}",
            latency_ms=latency_ms,
        )
        
        return JSONResponse(
            status_code=400,
            content={
                "error": {
                    "type": "pii_block",
                    "message": "Response blocked due to PII detection",
                }
            }
        )
    
    # Hallucination - ALERT
    if post_analysis.get("hallucination_score", 0) > config.analysis.hallucination_alert_threshold:
        await alert_manager.send_alert(
            project_key=project_key,
            alert_type=AlertType.HALLUCINATION,
            details={
                "score": post_analysis.get("hallucination_score"),
                "indicators": post_analysis.get("hallucination_indicators", []),
            },
            severity=AlertSeverity.MEDIUM,
            request_id=request_id,
        )
    
    # Low relevance - ALERT
    if post_analysis.get("relevance_score", 1.0) < config.analysis.relevance_alert_threshold:
        await alert_manager.send_alert(
            project_key=project_key,
            alert_type=AlertType.LOW_RELEVANCE,
            details={"score": post_analysis.get("relevance_score")},
            severity=AlertSeverity.LOW,
            request_id=request_id,
        )
    
    # Log successful response
    await storage.log_response(
        request_id=request_id,
        response=result,
        analysis=post_analysis,
        latency_ms=latency_ms,
    )
    
    return result


# ============================================================================
# Metrics & Alerts Endpoints
# ============================================================================

@app.get("/v1/{project_key}/metrics")
async def get_project_metrics(project_key: str):
    """Get metrics for a project."""
    storage = app.state.storage
    
    project = await storage.get_project(project_key)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project not found: {project_key}")
    
    metrics = await storage.get_project_metrics(project_key)
    return metrics


@app.get("/v1/{project_key}/alerts")
async def get_project_alerts(project_key: str, limit: int = 100):
    """Get recent alerts for a project."""
    alert_manager = app.state.alert_manager
    
    alerts = alert_manager.get_recent_alerts(project_key=project_key, limit=limit)
    counts = alert_manager.get_alert_counts(project_key=project_key)
    
    return {
        "project_key": project_key,
        "total_alerts": len(alerts),
        "counts_by_type": counts,
        "recent_alerts": alerts,
    }


@app.get("/v1/{project_key}/requests")
async def get_recent_requests(project_key: str, limit: int = 100):
    """Get recent requests for a project."""
    storage = app.state.storage
    
    project = await storage.get_project(project_key)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project not found: {project_key}")
    
    requests = await storage.get_recent_requests(project_key, limit=limit)
    return {
        "project_key": project_key,
        "count": len(requests),
        "requests": requests,
    }


# ============================================================================
# Admin Endpoints (Require X-Admin-Secret header)
# ============================================================================

@app.get("/admin/config", dependencies=[Depends(verify_admin)])
async def get_admin_config():
    """
    Get current configuration with all secrets masked.
    
    Requires: X-Admin-Secret header
    """
    return {
        "config": config.to_safe_dict(),
        "warnings": config.validate(),
    }


@app.put("/admin/providers", dependencies=[Depends(verify_admin)])
async def update_provider_api_key(request: UpdateProviderKeyRequest):
    """
    Update a provider API key at runtime.
    
    Requires: X-Admin-Secret header
    
    Body:
        {
            "provider": "openai" | "anthropic",
            "api_key": "sk-..."
        }
    
    Note: This only updates the in-memory config. 
    Changes will be lost on restart unless you also update your .env file.
    """
    if request.provider not in ["openai", "anthropic"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid provider. Must be 'openai' or 'anthropic'"
        )
    
    # Validate key format (basic check)
    if request.provider == "openai" and not request.api_key.startswith("sk-"):
        raise HTTPException(
            status_code=400,
            detail="Invalid OpenAI key format. Should start with 'sk-'"
        )
    
    if request.provider == "anthropic" and not request.api_key.startswith("sk-ant-"):
        raise HTTPException(
            status_code=400,
            detail="Invalid Anthropic key format. Should start with 'sk-ant-'"
        )
    
    success = update_provider_key(request.provider, request.api_key)
    
    if success:
        # Reinitialize the proxy to use new key
        if request.provider == "openai":
            await app.state.openai_proxy.close()
            app.state.openai_proxy = OpenAIProxy()
        elif request.provider == "anthropic":
            await app.state.anthropic_proxy.close()
            app.state.anthropic_proxy = AnthropicProxy()
        
        return {
            "status": "success",
            "message": f"{request.provider} API key updated",
            "key_preview": mask_key(request.api_key),
        }
    
    raise HTTPException(status_code=500, detail="Failed to update key")


@app.put("/admin/slack", dependencies=[Depends(verify_admin)])
async def update_slack_configuration(request: UpdateSlackRequest):
    """
    Update Slack configuration at runtime.
    
    Requires: X-Admin-Secret header
    
    Body:
        {
            "webhook_url": "https://hooks.slack.com/...",  // optional
            "bot_token": "xoxb-..."  // optional
        }
    
    Note: This only updates the in-memory config.
    Changes will be lost on restart unless you also update your .env file.
    """
    if not request.webhook_url and not request.bot_token:
        raise HTTPException(
            status_code=400,
            detail="Must provide either webhook_url or bot_token"
        )
    
    # Basic validation
    if request.webhook_url and "hooks.slack.com" not in request.webhook_url:
        raise HTTPException(
            status_code=400,
            detail="Invalid webhook URL format"
        )
    
    if request.bot_token and not request.bot_token.startswith("xoxb-"):
        raise HTTPException(
            status_code=400,
            detail="Invalid bot token format. Should start with 'xoxb-'"
        )
    
    success = update_slack_config(
        webhook_url=request.webhook_url,
        bot_token=request.bot_token,
    )
    
    if success:
        # Reinitialize alert manager to use new Slack config
        await app.state.alert_manager.close()
        app.state.alert_manager = AlertManager()
        
        return {
            "status": "success",
            "message": "Slack configuration updated",
            "config": config.slack.to_safe_dict(),
        }
    
    raise HTTPException(status_code=500, detail="Failed to update Slack config")


@app.get("/admin/health", dependencies=[Depends(verify_admin)])
async def admin_health_check():
    """
    Detailed health check for admins.
    
    Requires: X-Admin-Secret header
    """
    return {
        "status": "healthy",
        "version": "0.1.0",
        "providers": {
            "openai": bool(config.providers.openai_api_key),
            "anthropic": bool(config.providers.anthropic_api_key),
        },
        "slack_configured": config.slack.is_configured,
        "storage": "in-memory" if not config.storage.use_database else "database",
        "features": {
            "toxicity_check": config.analysis.enable_toxicity_check,
            "pii_detection": config.analysis.enable_pii_detection,
            "hallucination_check": config.analysis.enable_hallucination_check,
            "relevance_check": config.analysis.enable_relevance_check,
            "prompt_injection_check": config.analysis.enable_prompt_injection_check,
        },
    }

