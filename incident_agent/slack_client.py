"""Posts the incident brief to Slack.

Posts a real Slack Block Kit message via SLACK_WEBHOOK_URL when set;
otherwise renders the same payload to the console/log so the pipeline is
still fully exercised without live Slack credentials.
"""
import json

import requests

from incident_agent import config
from incident_agent.models import IncidentBrief


def _build_blocks(brief: IncidentBrief) -> dict:
    alert = brief.alert
    impact = brief.impact
    top = brief.correlation.top_suspect

    lines = [
        f"*:rotating_light: Incident Brief — {alert.title}*",
        f"*Service:* {alert.service}   *Severity:* {alert.severity}",
        f"*Error:* `{alert.error_signature}`",
        "",
        "*Likely root cause:*",
    ]
    if top:
        lines.append(f"`{top.commit.sha}` by {top.commit.author} — {top.commit.message} (score {top.score})")
        for r in top.reasons:
            lines.append(f"  - {r}")
    else:
        lines.append("No correlated commit found.")

    lines += [
        "",
        "*Impact:*",
        f"~{impact.affected_users} users affected, {impact.requests_failed} failed requests "
        f"over the last {impact.window_minutes}m ({impact.error_rate_pct}% error rate vs "
        f"{impact.baseline_error_rate_pct}% baseline, trend: {impact.trend})",
        "",
        "*Relevant runbooks:*",
    ]
    for rb in brief.runbooks:
        lines.append(f"  - {rb.title} (similarity {rb.similarity}) — {rb.path}")

    text = "\n".join(lines)
    return {
        "text": text,
        "blocks": [{"type": "section", "text": {"type": "mrkdwn", "text": text}}],
    }


def post_incident_brief(brief: IncidentBrief) -> dict:
    payload = _build_blocks(brief)
    if config.SLACK_AVAILABLE:
        resp = requests.post(config.SLACK_WEBHOOK_URL, json=payload, timeout=10)
        resp.raise_for_status()
        return {"mode": "live", "status": resp.status_code}

    print("\n===== [mock Slack post — set SLACK_WEBHOOK_URL to post for real] =====")
    print(payload["text"])
    print("=======================================================================\n")
    return {"mode": "mock", "payload": payload}
