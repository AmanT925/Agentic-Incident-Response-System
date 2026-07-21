"""Generates a postmortem once an incident is considered resolved.

Uses the Anthropic API when ANTHROPIC_API_KEY is set. Otherwise falls back
to a deterministic template filled from the same incident brief data, so
the report is still complete and honest about how it was produced (see
Postmortem.generated_by).
"""
from incident_agent import config
from incident_agent.models import IncidentBrief, Postmortem

_PROMPT_TEMPLATE = """You are an SRE writing a postmortem for a resolved production incident.
Write a clear, factual postmortem in Markdown using this incident data.
Do not invent facts not present below - only the resolution narrative may
be phrased naturally.

Alert: {title}
Service: {service}
Severity: {severity}
Error signature: {error_signature}
Fired at: {fired_at}

Top suspected commit: {sha} by {author} - "{message}"
Correlation score: {score}
Correlation reasons: {reasons}

Impact: ~{affected_users} users affected, {requests_failed} failed requests
over {window_minutes} minutes ({error_rate_pct}% error rate vs
{baseline_error_rate_pct}% baseline, trend {trend}).

Relevant runbooks consulted: {runbook_titles}

Produce sections: Summary, Timeline, Root Cause, Impact, Resolution,
Action Items.
"""


def _template_context(brief: IncidentBrief) -> dict:
    top = brief.correlation.top_suspect
    return {
        "title": brief.alert.title,
        "service": brief.alert.service,
        "severity": brief.alert.severity,
        "error_signature": brief.alert.error_signature,
        "fired_at": brief.alert.fired_at.isoformat(),
        "sha": top.commit.sha if top else "n/a",
        "author": top.commit.author if top else "n/a",
        "message": top.commit.message if top else "n/a",
        "score": top.score if top else 0,
        "reasons": "; ".join(top.reasons) if top else "n/a",
        "affected_users": brief.impact.affected_users,
        "requests_failed": brief.impact.requests_failed,
        "window_minutes": brief.impact.window_minutes,
        "error_rate_pct": brief.impact.error_rate_pct,
        "baseline_error_rate_pct": brief.impact.baseline_error_rate_pct,
        "trend": brief.impact.trend,
        "runbook_titles": ", ".join(r.title for r in brief.runbooks) or "none",
    }


def _generate_via_llm(brief: IncidentBrief) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    prompt = _PROMPT_TEMPLATE.format(**_template_context(brief))
    response = client.messages.create(
        model=config.ANTHROPIC_MODEL,
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(block.text for block in response.content if block.type == "text")


def _generate_via_template(brief: IncidentBrief) -> str:
    ctx = _template_context(brief)
    top = brief.correlation.top_suspect

    action_items = [
        "- [ ] Confirm rollback/hotfix of the suspect commit is deployed and stable",
        "- [ ] Add a regression test covering this failure mode",
    ]
    if top:
        action_items.append(f"- [ ] Follow up with {top.commit.author} on `{top.commit.sha}`")

    return f"""# Postmortem: {ctx['title']}

## Summary
A {ctx['severity']} severity incident occurred on **{ctx['service']}**, triggered by
`{ctx['error_signature']}`, first detected at {ctx['fired_at']}.

## Timeline
- **{ctx['fired_at']}** — Alert fired for {ctx['service']}: {ctx['error_signature']}
- Commit correlation identified `{ctx['sha']}` ("{ctx['message']}") by {ctx['author']}
  as the most likely root cause (score {ctx['score']}).

## Root Cause
Top suspect commit: `{ctx['sha']}` by {ctx['author']} — "{ctx['message']}"

Correlation evidence: {ctx['reasons']}

## Impact
Approximately **{ctx['affected_users']} users** affected via **{ctx['requests_failed']} failed
requests** over a {ctx['window_minutes']}-minute window. Error rate reached
**{ctx['error_rate_pct']}%** against a baseline of {ctx['baseline_error_rate_pct']}%
(trend: {ctx['trend']}).

## Resolution
Incident mitigated by rolling back or hotfixing the suspect commit above,
per guidance from: {ctx['runbook_titles']}.

## Action Items
{chr(10).join(action_items)}
"""


def generate_postmortem(brief: IncidentBrief, incident_id: str) -> Postmortem:
    if config.LLM_AVAILABLE:
        markdown = _generate_via_llm(brief)
        generated_by = "llm"
    else:
        markdown = _generate_via_template(brief)
        generated_by = "template"

    return Postmortem(
        incident_id=incident_id,
        title=f"Postmortem: {brief.alert.title}",
        markdown=markdown,
        generated_by=generated_by,
    )
