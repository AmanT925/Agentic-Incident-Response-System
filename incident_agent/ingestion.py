"""Alert ingestion: a webhook endpoint that accepts PagerDuty-style alert
payloads, plus a mock generator for local runs without a real PagerDuty
integration.
"""
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, Request

from incident_agent.agent import run_incident_pipeline
from incident_agent.models import Alert

app = FastAPI(title="Incident Response Agent")


def _alert_from_pagerduty_payload(payload: dict) -> Alert:
    """Normalizes a PagerDuty-style webhook payload into our Alert model."""
    incident = payload.get("incident", payload)
    custom = incident.get("custom_details", {})
    return Alert(
        id=str(incident.get("id", uuid.uuid4().hex[:8])),
        service=incident.get("service", {}).get("summary", custom.get("service", "unknown-service")),
        title=incident.get("title", "Untitled alert"),
        error_signature=custom.get("error_signature", incident.get("title", "")),
        stack_frames=custom.get("stack_frames", []),
        severity=incident.get("urgency", "high"),
        fired_at=datetime.now(timezone.utc),
        raw=payload,
    )


@app.post("/webhook/pagerduty")
async def pagerduty_webhook(request: Request):
    payload = await request.json()
    alert = _alert_from_pagerduty_payload(payload)
    brief, postmortem = run_incident_pipeline(alert)
    return {
        "incident_id": alert.id,
        "top_suspect": brief.correlation.top_suspect.commit.sha if brief.correlation.top_suspect else None,
        "postmortem_generated_by": postmortem.generated_by,
    }


@app.get("/health")
async def health():
    return {"status": "ok"}


def mock_alert(service: str = "checkout-service") -> Alert:
    """Builds a realistic mock alert for local demo runs, matching the
    checkout-service TypeError scenario in the fixture data."""
    return Alert(
        id=uuid.uuid4().hex[:8],
        service=service,
        title="Checkout failing with TypeError on cart total",
        error_signature=(
            "TypeError: unsupported operand type(s) for *: 'decimal.Decimal' and 'float'"
        ),
        stack_frames=[
            "services/checkout/pricing.py",
            "services/checkout/handlers.py",
        ],
        severity="critical",
        fired_at=datetime.now(timezone.utc),
        raw={"source": "mock"},
    )
