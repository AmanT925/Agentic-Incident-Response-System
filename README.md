# Agentic Incident Response System

An autonomous agent that responds to production incidents end-to-end: it
takes an alert, figures out which recent commit likely caused it, pulls up
the relevant runbook, estimates how many users are affected, posts a
structured brief to Slack, and writes the postmortem once it's done.

Every external integration (LLM, Slack, GitHub, vector DB) degrades to a
local mock when its credentials aren't set, so the whole pipeline runs
end-to-end with **zero API keys** — see [Running locally](#running-locally).

## Pipeline

```
alert (webhook / mock)
  -> commit correlation      (incident_agent/correlation.py, github_client.py)
  -> runbook retrieval        (incident_agent/knowledge_base.py)
  -> impact estimation        (incident_agent/impact.py)
  -> Slack incident brief     (incident_agent/slack_client.py)
  -> postmortem generation    (incident_agent/postmortem.py)
```

Orchestrated by `incident_agent/agent.py`, which wraps every stage in a
tracing span (`incident_agent/tracing.py`) so the full sequence of tool
calls and reasoning steps for an incident is written to `traces.jsonl` and
printed live — e.g. `commits_fetched`, `commit_correlated`,
`runbooks_retrieved`, `impact_estimated`, `brief_posted`,
`postmortem_generated`.

### 1. Alert ingestion (`incident_agent/ingestion.py`)
A FastAPI app exposing `POST /webhook/pagerduty`, which accepts a
PagerDuty-style incident payload and normalizes it into an `Alert`. A
`mock_alert()` helper produces a realistic alert (a `TypeError` from mixing
`Decimal`/`float` in checkout pricing) for local demo runs without a real
PagerDuty integration.

### 2. Commit correlation (`incident_agent/correlation.py`, `github_client.py`)
Pulls recent commits — from the real GitHub REST API if `GITHUB_TOKEN` +
`GITHUB_REPO` are set, otherwise from a local fixture
(`data/mock_repo/commits.json`) with the identical shape (sha, author,
message, changed files, unified diff, deploy timestamp). Every commit is
scored against the alert using three real signals, not naive timestamp
matching:

- **File overlap** — do the commit's changed files appear in the alert's
  stack trace?
- **Lexical overlap** — does the commit's diff/message share terms with the
  error signature (e.g. a `Decimal`/`float` `TypeError` surfaces a diff
  that touches `Decimal`/`float` arithmetic)?
- **Deploy proximity** — exponential time-decay from deploy to alert (a
  secondary signal, weighted lowest, so a well-timed but irrelevant commit
  can't outrank a relevant one — see `tests/test_correlation.py`).

Each score comes with human-readable reasons, so it's auditable rather
than a black box.

### 3. Runbook retrieval (`incident_agent/knowledge_base.py`)
Real semantic search: every runbook in `data/runbooks/` is embedded with a
`sentence-transformers` model (`all-MiniLM-L6-v2`, runs locally, no API
key) and queries are matched by cosine similarity — not keyword matching.
`tests/test_knowledge_base.py` checks this explicitly: a query sharing
almost no literal words with the target runbook still retrieves it.
Defaults to an in-memory index; if `DATABASE_URL` is set, it indexes into
Postgres/pgvector instead, behind the same interface.

### 4. Impact estimation (`incident_agent/impact.py`)
Queries a per-service request/error timeseries — a mock fixture in
`data/mock_logs/` by default, standing in for a real metrics backend — and
computes error rate vs. baseline, trend (rising/stable/falling via a
first-half/second-half comparison), failed requests, and estimated
affected users.

### 5. Slack brief (`incident_agent/slack_client.py`)
Posts a Block Kit message to `SLACK_WEBHOOK_URL` if set; otherwise prints
the identical formatted brief to the console so the integration is fully
exercised in mock mode.

### 6. Postmortem (`incident_agent/postmortem.py`)
Calls the Anthropic API if `ANTHROPIC_API_KEY` is set to write a narrative
postmortem from the incident data. Otherwise fills a deterministic
Markdown template from the same data (`Postmortem.generated_by` records
which path was used, so this is never silently faked).

## Stack

Python, FastAPI (webhook), `sentence-transformers` (real embeddings),
`requests` (GitHub/Slack HTTP), `anthropic` SDK (postmortems), optional
Postgres + `pgvector`, Docker.

## Running locally

Requires Python 3.11+ (tested on 3.13) and internet access on first run
only, to download the embedding model weights.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run the full pipeline once against a mock alert, print the brief,
# and write postmortem_<id>.md — no credentials needed:
python main.py demo

# Or start the webhook server:
python main.py serve
curl -X POST http://localhost:8000/webhook/pagerduty -H "Content-Type: application/json" -d '{
  "incident": {
    "id": "pd-1",
    "title": "Checkout failing",
    "service": {"summary": "checkout-service"},
    "urgency": "high",
    "custom_details": {
      "error_signature": "TypeError: unsupported operand type(s) for *: '\''decimal.Decimal'\'' and '\''float'\''",
      "stack_frames": ["services/checkout/pricing.py"]
    }
  }
}'
```

Trace output streams to stdout and accumulates in `traces.jsonl`.

### Enabling live integrations

Copy `.env.example` to `.env` and fill in any subset of these — each one
independently switches that stage from mock to live:

| Variable | Effect |
|---|---|
| `ANTHROPIC_API_KEY` | Postmortems generated by Claude instead of the template |
| `SLACK_WEBHOOK_URL` | Briefs posted to a real Slack channel |
| `GITHUB_TOKEN` + `GITHUB_REPO` | Commits pulled from a real GitHub repo instead of the fixture |
| `DATABASE_URL` | Runbook embeddings persisted in Postgres/pgvector instead of in-memory |

### Tests

```bash
python -m pytest -q
```

Covers commit-correlation scoring/ranking (including that deploy proximity
alone can't outrank a genuinely relevant commit), impact-estimation math,
and that runbook retrieval is real semantic search rather than keyword
overlap.

### Docker

```bash
docker compose up --build
```

Builds the image (pre-downloading the embedding model), starts the
webhook server on `:8000`, and reads the same env vars from `.env` for any
live integrations you've enabled.

## Design notes / integrity

- Commit correlation inspects real diffs, changed files, and commit
  messages — never just "closest timestamp wins."
- Runbook retrieval is real embedding similarity search.
- Every tool call and reasoning step is traced to `traces.jsonl`.
- Nothing pretends to be live when it's mocked: `IncidentBrief`/Slack
  responses report `mode: "mock"` vs `"live"`, and `Postmortem` records
  `generated_by: "template"` vs `"llm"`.
