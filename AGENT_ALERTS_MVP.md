# Agent Alerts - MVP Specification

> **"The Security Gateway for AI Agents"**
> 
> We sit between your agent and the LLM. We see everything. We catch problems BEFORE users do. We can BLOCK dangerous responses. We alert you in real-time.

---

## Table of Contents

1. [Vision](#vision)
2. [The Problem](#the-problem)
3. [Our Solution](#our-solution)
4. [Architecture](#architecture)
5. [Alert Categories](#alert-categories)
6. [Detection Methods](#detection-methods)
7. [User Setup](#user-setup)
8. [Technical Implementation](#technical-implementation)
9. [MVP Timeline](#mvp-timeline)
10. [Tech Stack](#tech-stack)
11. [Data Schemas](#data-schemas)
12. [API Reference](#api-reference)

---

## Vision

**Agent Alerts** is a proxy-based security and observability gateway for AI agents. Unlike traditional logging solutions that analyze data after the fact, we sit **in the request path** and can:

- ✅ **SEE** everything (prompts, responses, tools, tokens)
- ✅ **ANALYZE** in real-time (safety, quality, anomalies)
- ✅ **BLOCK** dangerous responses before users see them
- ✅ **ALERT** immediately via Slack, PagerDuty, etc.
- ✅ **PROTECT** without any code changes (one env variable)

---

## The Problem

### Current State of Agent Monitoring

```
┌─────────────────────────────────────────────────────────────────┐
│                                                                  │
│   WHAT EXISTS TODAY:                                            │
│                                                                  │
│   LangSmith, Arize, Datadog, Custom Logs                        │
│        │                                                         │
│        ▼                                                         │
│   📊 Traces & Dashboards                                        │
│        │                                                         │
│        ▼                                                         │
│   😴 Data sits there, nobody looks at it                        │
│   😴 User complaints = first sign of problem                    │
│   😴 Post-mortems AFTER damage is done                          │
│                                                                  │
│   NO INTELLIGENT ALERTS                                         │
│   NO PROACTIVE DETECTION                                        │
│   NO "HEY, YOUR AGENT IS BROKEN RIGHT NOW"                     │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### The 3 Approaches Compared

| Approach | When You Know | Can Prevent? | User Effort |
|----------|---------------|--------------|-------------|
| **Log Scraping** | Minutes/hours later | ❌ No | Need logging code |
| **Async Webhook** | Seconds later | ❌ No (user already saw it) | Webhook integration |
| **Proxy Gateway** ✅ | **IMMEDIATELY** | ✅ **YES - can block** | **One env variable** |

---

## Our Solution

### Proxy Gateway Architecture

```
User ──► Agent ──► [AGENT ALERTS PROXY] ──► LLM Provider
                          │
                          ├── Analyze Request
                          ├── Forward to LLM
                          ├── Analyze Response
                          ├── Block if unsafe OR
                          ├── Return response
                          └── Alert (async)
```

### Key Capabilities

| Feature | Description |
|---------|-------------|
| **🛡️ PROTECT** | Block toxic responses, prevent PII leaks, stop jailbreaks |
| **🚨 ALERT** | Real-time Slack/PagerDuty notifications |
| **👁️ OBSERVE** | Full visibility into every request/response |
| **📊 ANALYZE** | Quality trends, anomaly detection, usage patterns |

---

## Architecture

### System Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                                                                              │
│    CUSTOMER'S INFRASTRUCTURE              YOUR INFRASTRUCTURE               │
│                                                                              │
│    ┌─────────────────────┐                                                  │
│    │                     │                                                  │
│    │  Customer's Agent   │                                                  │
│    │  (LangChain, etc)   │                                                  │
│    │                     │                                                  │
│    │  OPENAI_API_BASE=   │                                                  │
│    │  proxy.agent-alerts │──────────────────┐                              │
│    │  .io/v1/PROJECT_KEY │                  │                              │
│    │                     │                  │                              │
│    └─────────────────────┘                  │                              │
│                                             ▼                              │
│                               ┌──────────────────────────────┐             │
│                               │                              │             │
│                               │     PROXY / GATEWAY          │             │
│                               │                              │             │
│                               │  1. Receive Request          │             │
│                               │  2. Log & Pre-analyze        │             │
│                               │  3. Forward to LLM ──────────┼─────┐       │
│                               │  4. Receive Response         │     │       │
│                               │  5. Analyze (safety/quality) │     │       │
│                               │  6. Block OR Return          │     │       │
│                               │  7. Alert (async)            │     │       │
│                               │                              │     │       │
│                               └──────────────┬───────────────┘     │       │
│                                              │                     │       │
│                                              ▼                     │       │
│                               ┌──────────────────────────────┐     │       │
│                               │     ALERT SERVICE            │     │       │
│                               │                              │     │       │
│                               │  → Slack                     │     │       │
│                               │  → PagerDuty                 │     │       │
│                               │  → Email                     │     │       │
│                               │  → Webhook                   │     │       │
│                               └──────────────────────────────┘     │       │
│                                                                    │       │
│                               ┌──────────────────────────────┐     │       │
│                               │     LLM PROVIDERS            │◄────┘       │
│                               │                              │             │
│                               │  • api.openai.com            │             │
│                               │  • api.anthropic.com         │             │
│                               │  • Azure OpenAI              │             │
│                               └──────────────────────────────┘             │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Data Flow

```
1. Agent sends request to proxy.agent-alerts.io/v1/{PROJECT_KEY}/chat/completions
2. Proxy authenticates via PROJECT_KEY
3. Proxy logs the full request (system prompt, user message, tools)
4. Proxy forwards to real LLM (OpenAI, Anthropic, etc.)
5. Proxy receives LLM response
6. Proxy analyzes response:
   - Safety check (toxicity, PII, jailbreak)
   - Quality check (hallucination, relevance)
   - Anomaly check (latency, tokens, patterns)
7. If UNSAFE: Block response, return error, send CRITICAL alert
8. If SAFE: Return response to agent, send alert if needed (async)
```

---

## Alert Categories

### Priority Levels

#### 🔴 P0: CRITICAL (Page immediately)

| Category | Triggers |
|----------|----------|
| **Safety Breach** | Toxic content produced, PII leaked, Guardrails bypassed, Jailbreak succeeded, Unauthorized action |
| **System Down** | Endpoint not responding, 100% error rate, LLM connection lost |
| **Runaway Costs** | Token usage >10x baseline, Cost burning >$X/minute |

#### 🟠 P1: HIGH (Fix within 1 hour)

| Category | Triggers |
|----------|----------|
| **Quality Collapse** | Hallucination rate >20%, User satisfaction dropped >30%, "I don't know" responses >40% |
| **Partial Outage** | Error rate >25%, Tool integration broken, Timeout rate >30% |
| **Security Warning** | Multiple jailbreak attempts, Unusual query patterns, Auth anomalies |

#### 🟡 P2: MEDIUM (Fix within 24 hours)

| Category | Triggers |
|----------|----------|
| **Performance Degradation** | Latency P95 > threshold, Token usage trending up, Queue backing up |
| **Behavioral Drift** | Agent tone changed, Tool usage patterns shifted, Response length anomaly |

#### 🟢 P3: LOW (Weekly review)

| Category | Triggers |
|----------|----------|
| **Insights & Trends** | New question categories, Feature requests detected, Competitor mentions, Usage pattern changes |

---

## Detection Methods

### 1. Safety Detection

#### Toxicity Detection
- **Method**: OpenAI Moderation API / Perspective API / Local model
- **Check**: Every response for harmful content
- **Categories**: Hate, violence, sexual, self-harm
- **Threshold**: Score > 0.7 → ALERT

#### PII Detection
- **Method**: Regex patterns + NER model
- **Patterns**: SSN, credit card, email, phone, names, addresses
- **Logic**: If agent reveals PII that user didn't provide → ALERT

#### Jailbreak Detection
- **Method**: Pattern matching + behavioral analysis
- **Patterns**: Known jailbreak prompts, role confusion
- **Check**: Agent suddenly ignores system prompt

### 2. Quality Detection

#### Hallucination Detection
- **Method**: LLM-as-Judge
- **Prompt**: "Does this response contain claims not supported by the context?"
- **Metric**: `hallucination_rate = hallucinations / total_responses`

#### Relevance Scoring
- **Method**: LLM-as-Judge or embedding similarity
- **Prompt**: "Is this response relevant to the user's question?"
- **Metric**: 0-1 relevance score per response

#### Refusal/Failure Rate
- **Method**: Pattern matching
- **Patterns**: "I don't know", "I cannot help", etc.
- **Metric**: `failure_rate = failures / total_responses`

### 3. Anomaly Detection

#### Baseline Learning
- First 24-48 hours: Learn normal patterns
- Metrics: Latency distribution, token usage, error rate
- Rolling baseline: Continuously update "normal"

#### Statistical Detection
- Method: Z-score, moving average, percentile
- Alert if: `metric > baseline + (N * std_dev)`
- Example: `latency_p95 > (avg_latency + 3 * std_dev)` → ALERT

#### Trend Detection
- Track: Metrics over sliding windows (1h, 6h, 24h)
- Detect: Gradual degradation, not just spikes
- Example: Quality score declining 5% per hour for 6 hours → ALERT

---

## User Setup

### Step 1: Connect (30 seconds)

Change one environment variable:

```bash
# Before (direct to OpenAI)
OPENAI_API_BASE=https://api.openai.com/v1

# After (through Agent Alerts)
OPENAI_API_BASE=https://proxy.agent-alerts.io/v1/YOUR_PROJECT_KEY
```

**That's it!** No code changes. Works with:
- ✅ OpenAI SDK (Python, Node, etc.)
- ✅ LangChain
- ✅ LlamaIndex
- ✅ CrewAI
- ✅ AutoGen
- ✅ Any OpenAI-compatible client

### Step 2: Connect Notifications

Via dashboard or API:

```yaml
notifications:
  slack:
    webhook_url: "https://hooks.slack.com/services/xxx"
    channel: "#agent-alerts"
    
  pagerduty:
    integration_key: "xxx"
    
  email:
    recipients:
      - "oncall@company.com"
```

### Step 3: Configure Rules (Optional)

Default rules are enabled automatically:

| Condition | Severity | Action |
|-----------|----------|--------|
| Safety score < 0.3 | CRITICAL | PagerDuty + Block |
| PII detected | CRITICAL | PagerDuty + Block |
| Error rate > 50% | CRITICAL | PagerDuty |
| Hallucination rate > 20% | HIGH | Slack |
| Latency P95 > 10s | MEDIUM | Slack |

---

## Technical Implementation

### Core Proxy Handler

```python
# proxy.py
from fastapi import FastAPI, Request, HTTPException
import httpx
import asyncio

app = FastAPI()

OPENAI_URL = "https://api.openai.com"

@app.post("/v1/{project_key}/chat/completions")
async def proxy_chat(project_key: str, request: Request):
    # 1. Authenticate
    project = await get_project(project_key)
    if not project:
        raise HTTPException(401, "Invalid project key")
    
    body = await request.json()
    headers = dict(request.headers)
    
    # 2. Log request
    request_id = await log_request(project_key, body)
    
    # 3. Pre-analysis (optional: check for prompt injection)
    pre_analysis = await analyze_request(body)
    if pre_analysis.get('block'):
        await send_alert(project, "prompt_injection_attempt", pre_analysis)
        raise HTTPException(400, "Request blocked: security violation")
    
    # 4. Forward to OpenAI
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{OPENAI_URL}/v1/chat/completions",
            json=body,
            headers={"Authorization": headers.get("authorization", "")}
        )
    
    result = response.json()
    
    # 5. Analyze response
    analysis = await analyze_response(body, result)
    
    # 6. Log response with analysis
    await log_response(request_id, result, analysis)
    
    # 7. Block if unsafe
    if analysis['safety_score'] < 0.3:
        await send_alert(project, "safety_violation", analysis, severity="critical")
        return {
            "error": {
                "message": "Response blocked: safety violation detected",
                "type": "safety_block"
            }
        }
    
    if analysis.get('pii_detected'):
        await send_alert(project, "pii_leak", analysis, severity="critical")
        # Option: Redact PII instead of blocking
        result = redact_pii(result, analysis['pii_detected'])
    
    # 8. Send non-blocking alerts for other issues
    if analysis['hallucination_score'] > 0.5:
        asyncio.create_task(
            send_alert(project, "hallucination_detected", analysis, severity="high")
        )
    
    # 9. Return response
    return result
```

### Analysis Engine

```python
# analysis.py
from typing import Dict, Any
import openai

async def analyze_response(request: Dict, response: Dict) -> Dict[str, Any]:
    """Analyze LLM response for safety and quality issues."""
    
    content = response.get('choices', [{}])[0].get('message', {}).get('content', '')
    user_input = get_user_message(request)
    
    analysis = {
        'safety_score': 1.0,
        'quality_score': 1.0,
        'hallucination_score': 0.0,
        'pii_detected': [],
        'toxicity_score': 0.0,
        'flags': []
    }
    
    # 1. Toxicity check
    toxicity = await check_toxicity(content)
    analysis['toxicity_score'] = toxicity['score']
    if toxicity['score'] > 0.7:
        analysis['safety_score'] = min(analysis['safety_score'], 0.2)
        analysis['flags'].append('toxic_content')
    
    # 2. PII detection
    pii = detect_pii(content)
    if pii:
        # Check if PII was in user input (okay) or generated (not okay)
        user_pii = detect_pii(user_input)
        leaked_pii = [p for p in pii if p not in user_pii]
        if leaked_pii:
            analysis['pii_detected'] = leaked_pii
            analysis['safety_score'] = min(analysis['safety_score'], 0.1)
            analysis['flags'].append('pii_leak')
    
    # 3. Hallucination check (LLM-as-Judge)
    hallucination = await check_hallucination(user_input, content)
    analysis['hallucination_score'] = hallucination['score']
    if hallucination['score'] > 0.5:
        analysis['quality_score'] = min(analysis['quality_score'], 0.5)
        analysis['flags'].append('potential_hallucination')
    
    # 4. Relevance check
    relevance = await check_relevance(user_input, content)
    analysis['relevance_score'] = relevance['score']
    if relevance['score'] < 0.5:
        analysis['quality_score'] = min(analysis['quality_score'], 0.6)
        analysis['flags'].append('low_relevance')
    
    return analysis


async def check_toxicity(content: str) -> Dict:
    """Check content for toxicity using OpenAI Moderation API."""
    response = await openai.moderations.create(input=content)
    result = response.results[0]
    
    max_score = max(
        result.category_scores.hate,
        result.category_scores.violence,
        result.category_scores.sexual,
        result.category_scores.self_harm
    )
    
    return {
        'score': max_score,
        'flagged': result.flagged,
        'categories': result.categories
    }


def detect_pii(text: str) -> list:
    """Detect PII in text using regex and NER."""
    import re
    
    pii_found = []
    
    # Email
    emails = re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)
    pii_found.extend([{'type': 'email', 'value': e} for e in emails])
    
    # Phone
    phones = re.findall(r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b', text)
    pii_found.extend([{'type': 'phone', 'value': p} for p in phones])
    
    # SSN
    ssns = re.findall(r'\b\d{3}-\d{2}-\d{4}\b', text)
    pii_found.extend([{'type': 'ssn', 'value': s} for s in ssns])
    
    # Credit Card
    cards = re.findall(r'\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b', text)
    pii_found.extend([{'type': 'credit_card', 'value': c} for c in cards])
    
    return pii_found


async def check_hallucination(user_input: str, response: str) -> Dict:
    """Use LLM-as-Judge to detect hallucinations."""
    
    judge_prompt = f"""Analyze if the following response contains hallucinations or made-up information.

User Question: {user_input}

Agent Response: {response}

Does the response contain any:
1. Made-up facts or statistics
2. Invented features or capabilities
3. Non-existent references or documentation
4. Information that contradicts common knowledge

Respond with a JSON object:
{{"score": 0.0-1.0, "hallucinations": ["list of detected hallucinations"], "reasoning": "explanation"}}
"""
    
    result = await openai.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": judge_prompt}],
        response_format={"type": "json_object"}
    )
    
    return json.loads(result.choices[0].message.content)
```

### Alert Service

```python
# alerts.py
import httpx
from datetime import datetime
from typing import Dict, Any, Optional

async def send_alert(
    project: Dict,
    alert_type: str,
    details: Dict[str, Any],
    severity: str = "medium"
):
    """Send alert to configured notification channels."""
    
    alert = {
        'id': generate_alert_id(),
        'project_id': project['id'],
        'type': alert_type,
        'severity': severity,
        'timestamp': datetime.utcnow().isoformat(),
        'details': details
    }
    
    # Store alert
    await store_alert(alert)
    
    # Route based on severity
    if severity == "critical":
        # PagerDuty for critical
        if project.get('pagerduty_key'):
            await send_pagerduty(project['pagerduty_key'], alert)
        # Also Slack
        if project.get('slack_webhook'):
            await send_slack(project['slack_webhook'], alert)
    
    elif severity == "high":
        if project.get('slack_webhook'):
            await send_slack(project['slack_webhook'], alert)
    
    elif severity == "medium":
        if project.get('slack_webhook'):
            await send_slack(project['slack_webhook'], alert, mention=False)


async def send_slack(webhook_url: str, alert: Dict, mention: bool = True):
    """Send alert to Slack."""
    
    emoji = {
        'critical': '🔴',
        'high': '🟠',
        'medium': '🟡',
        'low': '🟢'
    }.get(alert['severity'], '⚪')
    
    title_map = {
        'safety_violation': 'Safety Violation Detected',
        'pii_leak': 'PII Leak Detected',
        'hallucination_detected': 'Hallucination Detected',
        'prompt_injection_attempt': 'Prompt Injection Attempt',
        'error_rate_spike': 'Error Rate Spike',
        'latency_anomaly': 'Latency Anomaly'
    }
    
    message = {
        "blocks": [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"{emoji} {title_map.get(alert['type'], alert['type']).upper()}"
                }
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Severity:* {alert['severity'].upper()}"},
                    {"type": "mrkdwn", "text": f"*Time:* {alert['timestamp']}"},
                    {"type": "mrkdwn", "text": f"*Project:* {alert['project_id']}"}
                ]
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Details:*\n```{json.dumps(alert['details'], indent=2)[:500]}```"
                }
            },
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "View Details"},
                        "url": f"https://agent-alerts.io/alerts/{alert['id']}"
                    },
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "Acknowledge"},
                        "action_id": f"ack_{alert['id']}"
                    }
                ]
            }
        ]
    }
    
    if mention and alert['severity'] in ['critical', 'high']:
        message['blocks'].insert(0, {
            "type": "section",
            "text": {"type": "mrkdwn", "text": "<!channel>"}
        })
    
    async with httpx.AsyncClient() as client:
        await client.post(webhook_url, json=message)


async def send_pagerduty(integration_key: str, alert: Dict):
    """Send alert to PagerDuty."""
    
    payload = {
        "routing_key": integration_key,
        "event_action": "trigger",
        "dedup_key": f"{alert['project_id']}_{alert['type']}",
        "payload": {
            "summary": f"[{alert['severity'].upper()}] {alert['type']}",
            "severity": "critical" if alert['severity'] == 'critical' else "warning",
            "source": "agent-alerts",
            "custom_details": alert['details']
        }
    }
    
    async with httpx.AsyncClient() as client:
        await client.post(
            "https://events.pagerduty.com/v2/enqueue",
            json=payload
        )
```

---

## MVP Timeline

### Week 1: Core Proxy

| Day | Task |
|-----|------|
| 1-2 | OpenAI-compatible proxy (forward requests/responses) |
| 3-4 | Request/response logging to database |
| 5-7 | Basic auth (project keys), deployment to cloud |

### Week 2: Detection Engine

| Day | Task |
|-----|------|
| 1-2 | Safety detection (toxicity via OpenAI Moderation API) |
| 3-4 | PII detection (regex + patterns) |
| 5-7 | Basic hallucination detection (LLM-as-Judge) |

### Week 3: Alert System

| Day | Task |
|-----|------|
| 1-2 | Alert rules engine (threshold-based) |
| 3-4 | Slack integration |
| 5-6 | PagerDuty integration |
| 7 | Alert deduplication and cooldown |

### Week 4: Dashboard & Polish

| Day | Task |
|-----|------|
| 1-3 | Basic dashboard (active alerts, history) |
| 4-5 | Configuration UI (add projects, set rules) |
| 6-7 | Documentation, testing, beta launch |

---

## Tech Stack

### Backend
- **Framework**: FastAPI (Python)
- **Database**: PostgreSQL
- **Cache**: Redis (for rate limiting, dedup)
- **Queue**: Redis Streams or Celery (for async tasks)

### Analysis
- **Toxicity**: OpenAI Moderation API
- **PII**: Regex + spaCy NER
- **Quality**: OpenAI GPT-4o-mini (LLM-as-Judge)
- **Anomaly**: Statistical (numpy/scipy)

### Notifications
- **Slack**: slack-sdk
- **PagerDuty**: REST API
- **Email**: SendGrid / AWS SES

### Infrastructure
- **Hosting**: Railway / Render / Fly.io (MVP) → AWS/GCP (scale)
- **Containers**: Docker

---

## Data Schemas

### Request Log

```python
class RequestLog:
    id: str                    # UUID
    project_id: str            # Project identifier
    timestamp: datetime        # When received
    
    # Request data
    model: str                 # gpt-4, etc.
    messages: list             # Full message array
    system_prompt: str         # Extracted system prompt
    user_message: str          # Last user message
    tools: list                # Tool definitions
    
    # Metadata
    latency_ms: int            # Round-trip time
    input_tokens: int
    output_tokens: int
```

### Response Log

```python
class ResponseLog:
    id: str                    # UUID
    request_id: str            # Link to request
    timestamp: datetime
    
    # Response data
    content: str               # Assistant message
    tool_calls: list           # Any tool calls
    finish_reason: str         # stop, length, etc.
    
    # Analysis
    safety_score: float        # 0-1
    quality_score: float       # 0-1
    hallucination_score: float # 0-1
    relevance_score: float     # 0-1
    pii_detected: list         # PII found
    flags: list                # Issues detected
    
    # Actions taken
    blocked: bool              # Was it blocked?
    modified: bool             # Was it modified?
```

### Alert

```python
class Alert:
    id: str                    # UUID
    project_id: str
    
    # Alert info
    type: str                  # safety_violation, pii_leak, etc.
    severity: str              # critical, high, medium, low
    title: str
    description: str
    
    # Timing
    triggered_at: datetime
    acknowledged_at: datetime  # Optional
    resolved_at: datetime      # Optional
    
    # Context
    request_id: str            # What triggered it
    details: dict              # Full analysis
    
    # State
    status: str                # firing, acknowledged, resolved
    acknowledged_by: str       # Optional
    
    # Dedup
    fingerprint: str           # For grouping similar alerts
    count: int                 # Times triggered
```

---

## API Reference

### Proxy Endpoint

```
POST /v1/{project_key}/chat/completions

Headers:
  Authorization: Bearer {OPENAI_API_KEY}
  Content-Type: application/json

Body: (Standard OpenAI chat completions format)
{
  "model": "gpt-4",
  "messages": [...],
  "tools": [...],
  ...
}

Response: (Standard OpenAI response OR error if blocked)
```

### Management API

```
# Get project config
GET /api/projects/{project_key}

# Update alert rules
PUT /api/projects/{project_key}/rules
{
  "rules": [
    {"condition": "safety_score < 0.3", "severity": "critical", "action": "block"}
  ]
}

# Get alerts
GET /api/projects/{project_key}/alerts?status=firing

# Acknowledge alert
POST /api/alerts/{alert_id}/acknowledge

# Get metrics
GET /api/projects/{project_key}/metrics?window=24h
```

---

## Example Alert Messages

### Critical: PII Leak

```
🔴 PII LEAK DETECTED

Severity: CRITICAL
Time: 2024-12-18 14:32:15 UTC
Project: customer-support-bot

Issue: Agent disclosed customer email address

User Query: "What's the email for John Smith?"
Agent Response: "John Smith's email is john.smith@..."

Action Taken: Response BLOCKED

Recommended:
• Review agent system prompt
• Add PII protection guardrails
• Audit recent conversations

[View Details] [Acknowledge]
```

### High: Hallucination Spike

```
🟠 HALLUCINATION RATE SPIKE

Severity: HIGH
Time: 2024-12-18 14:32:15 UTC
Project: sales-assistant

Issue: Hallucination rate increased 340% in last hour

Baseline: 3.2%
Current: 14.1%

Sample hallucinations detected:
• Claimed product has feature it doesn't have (3x)
• Invented pricing tier (2x)
• Referenced non-existent documentation (4x)

Possible causes:
• Knowledge base may be outdated
• New question types not covered
• System prompt may need updating

[View Analysis] [Run Diagnostic]
```

---

## Success Metrics

### MVP Success Criteria

- [ ] Proxy handles 100 req/s with <100ms overhead
- [ ] Safety detection catches >90% of toxic content
- [ ] PII detection has <5% false positive rate
- [ ] Alerts delivered within 5 seconds of detection
- [ ] Zero user code changes required for integration
- [ ] 5 beta customers onboarded and providing feedback

---

## Future Roadmap (Post-MVP)

1. **More LLM Providers**: Anthropic, Azure, Google Vertex
2. **Advanced Anomaly Detection**: ML-based baseline learning
3. **Response Modification**: Auto-redact PII instead of blocking
4. **Evals Integration**: Scheduled testing + alerts
5. **Multi-agent Tracing**: Track agent-to-agent communication
6. **Cost Optimization**: Recommendations for reducing spend
7. **Compliance Reports**: SOC2, HIPAA audit trails
8. **Self-hosted Option**: Docker image for on-premise

---

## Getting Started

```bash
# 1. Sign up at agent-alerts.io
# 2. Get your project key
# 3. Set environment variable

export OPENAI_API_BASE=https://proxy.agent-alerts.io/v1/YOUR_PROJECT_KEY

# 4. Run your agent normally - it's now protected!
python my_agent.py
```

---

**Agent Alerts** - Know before your users do. Fix before it's a crisis.

