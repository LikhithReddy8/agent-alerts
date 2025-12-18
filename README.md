# Agent Alerts Platform

> Real-time security gateway for AI agents. Zero code changes required.

## What It Does

Sits between your AI agent and LLM providers (OpenAI, Anthropic) to:

- **Block** dangerous responses (toxic content, PII leaks)
- **Alert** on quality issues (hallucinations, irrelevant responses)
- **Monitor** all requests/responses with analysis

## Quick Start

### 1. Install

```bash
pip install -r requirements.txt
```

### 2. Configure

```bash
cp env.example .env
# Edit .env with your settings
```

Minimal config (in-memory, no external services):

```bash
# Just set your OpenAI key for toxicity checking (optional)
OPENAI_API_KEY=sk-...

# Or disable toxicity check entirely
ENABLE_TOXICITY_CHECK=false
```

### 3. Run

```bash
uvicorn src.main:app --reload --port 8080
```

### 4. Use

Change your OpenAI base URL:

```python
# Before
client = OpenAI()

# After
client = OpenAI(
    base_url="http://localhost:8080/v1/my-project"
)
```

That's it! All requests now go through the safety gateway.

## Supported Providers

### OpenAI

```
POST http://localhost:8080/v1/{project-key}/chat/completions
```

### Anthropic

```
POST http://localhost:8080/v1/{project-key}/anthropic/messages
```

## Configuration

All settings via environment variables. See `env.example` for full list.

### Key Settings

| Variable | Default | Description |
|----------|---------|-------------|
| `USE_DATABASE` | `false` | Use database (true) or in-memory (false) |
| `AUTO_CREATE_PROJECTS` | `true` | Auto-create projects on first request |
| `ENABLE_TOXICITY_CHECK` | `true` | Enable OpenAI Moderation API |
| `SLACK_WEBHOOK_URL` | - | Slack webhook for alerts |
| `SLACK_BOT_TOKEN` | - | Alternative: Slack bot token |

### Slack Setup

**Option 1: Webhook** (simpler)
1. Create Incoming Webhook in Slack
2. Set `SLACK_WEBHOOK_URL`

**Option 2: Bot Token** (more flexible)
1. Create Slack App with `chat:write` scope
2. Set `SLACK_BOT_TOKEN` and `SLACK_DEFAULT_CHANNEL`

## API Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /health` | Health check |
| `GET /docs` | OpenAPI documentation |
| `POST /v1/{project}/chat/completions` | OpenAI proxy |
| `POST /v1/{project}/anthropic/messages` | Anthropic proxy |
| `GET /v1/{project}/metrics` | Project metrics |
| `GET /v1/{project}/alerts` | Recent alerts |
| `GET /v1/{project}/requests` | Recent requests |

### Admin Endpoints (Require `X-Admin-Secret` header)

| Endpoint | Description |
|----------|-------------|
| `GET /admin/config` | View config (secrets masked) |
| `GET /admin/health` | Detailed health check |
| `PUT /admin/providers` | Update API keys at runtime |
| `PUT /admin/slack` | Update Slack config at runtime |

## Alert Types

| Type | Severity | Action |
|------|----------|--------|
| `SAFETY_VIOLATION` | CRITICAL | **Blocks** response |
| `PII_DETECTED` | CRITICAL | **Blocks** response |
| `PROMPT_INJECTION` | HIGH | **Blocks** request |
| `HALLUCINATION` | MEDIUM | Alert only |
| `LOW_RELEVANCE` | LOW | Alert only |
| `ERROR` | HIGH | Alert only |

## Security

### Admin Authentication

Admin endpoints require the `X-Admin-Secret` header:

```bash
# If ADMIN_SECRET not set, check startup logs for auto-generated secret
curl -H "X-Admin-Secret: your-secret" http://localhost:8080/admin/config
```

### Update API Keys at Runtime

No restart needed to change API keys:

```bash
# Update OpenAI key
curl -X PUT http://localhost:8080/admin/providers \
  -H "X-Admin-Secret: your-secret" \
  -H "Content-Type: application/json" \
  -d '{"provider": "openai", "api_key": "sk-new-key..."}'

# Update Anthropic key
curl -X PUT http://localhost:8080/admin/providers \
  -H "X-Admin-Secret: your-secret" \
  -H "Content-Type: application/json" \
  -d '{"provider": "anthropic", "api_key": "sk-ant-new-key..."}'

# Update Slack webhook
curl -X PUT http://localhost:8080/admin/slack \
  -H "X-Admin-Secret: your-secret" \
  -H "Content-Type: application/json" \
  -d '{"webhook_url": "https://hooks.slack.com/services/..."}'
```

### Security Features

- **No key logging**: API keys are never written to logs
- **Masked responses**: All secrets masked in `/admin/config`
- **Secure by default**: Admin secret auto-generated if not set
- **No key storage**: Keys are only in memory (lost on restart unless in .env)

## Project Structure

```
src/
├── main.py           # FastAPI app, proxy endpoints
├── config.py         # Centralized configuration
├── storage/          # Data persistence (in-memory/DB)
├── analysis/         # Safety & quality analyzers
├── alerts/           # Alert management & Slack
└── proxy/            # LLM provider proxies
```

## Development

```bash
# Install dev dependencies
pip install -r requirements.txt

# Run with auto-reload
uvicorn src.main:app --reload --port 8080

# Check logs
tail -f logs/agent_alerts.log
```

## License

MIT
