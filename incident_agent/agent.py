"""Orchestrates the end-to-end incident response pipeline:

alert -> commit correlation -> runbook retrieval -> impact estimation
-> Slack brief -> postmortem

Every stage runs inside a tracing span so the full reasoning/tool-call
sequence is auditable in traces.jsonl.
"""
from datetime import timedelta

from incident_agent import correlation, github_client, impact, postmortem, slack_client
from incident_agent.knowledge_base import KnowledgeBase
from incident_agent.models import Alert, IncidentBrief, Postmortem
from incident_agent.tracing import Tracer

_kb = KnowledgeBase()


def _build_summary(brief_parts: dict) -> str:
    top = brief_parts["correlation"].top_suspect
    suspect = f"`{top.commit.sha}` ({top.commit.message})" if top else "no clear suspect commit"
    return (
        f"{brief_parts['alert'].service} is {brief_parts['impact'].trend} with "
        f"{brief_parts['impact'].error_rate_pct}% errors. Likely cause: {suspect}."
    )


def run_incident_pipeline(alert: Alert) -> tuple[IncidentBrief, Postmortem]:
    tracer = Tracer(incident_id=alert.id)
    tracer.log_reasoning(
        "alert_received",
        f"Received {alert.severity} alert '{alert.title}' for {alert.service}: {alert.error_signature}",
    )

    with tracer.span("github.fetch_recent_commits", service=alert.service) as out:
        since = alert.fired_at - timedelta(hours=24)
        commits = github_client.fetch_recent_commits(since=since)
        out["output"] = f"{len(commits)} commits fetched"
    tracer.log_reasoning("commits_fetched", f"Considering {len(commits)} commits from the last 24h")

    with tracer.span("correlation.correlate", alert_id=alert.id) as out:
        corr_result = correlation.correlate(alert, commits)
        out["output"] = (
            f"top={corr_result.top_suspect.commit.sha if corr_result.top_suspect else None}"
        )
    if corr_result.top_suspect:
        tracer.log_reasoning(
            "commit_correlated",
            f"Top suspect {corr_result.top_suspect.commit.sha} "
            f"(score {corr_result.top_suspect.score}): {'; '.join(corr_result.top_suspect.reasons)}",
        )

    with tracer.span("knowledge_base.search", query=alert.error_signature) as out:
        runbooks = _kb.search(alert.error_signature, top_k=3)
        out["output"] = [r.title for r in runbooks]
    tracer.log_reasoning(
        "runbooks_retrieved",
        f"Top runbook matches: {[(r.title, r.similarity) for r in runbooks]}",
    )

    with tracer.span("impact.estimate_impact", service=alert.service) as out:
        impact_estimate = impact.estimate_impact(alert.service)
        out["output"] = f"{impact_estimate.affected_users} users, {impact_estimate.error_rate_pct}% errors"
    tracer.log_reasoning(
        "impact_estimated",
        f"~{impact_estimate.affected_users} users affected, trend {impact_estimate.trend}",
    )

    brief_parts = {"alert": alert, "correlation": corr_result, "impact": impact_estimate}
    brief = IncidentBrief(
        alert=alert,
        correlation=corr_result,
        runbooks=runbooks,
        impact=impact_estimate,
        summary=_build_summary(brief_parts),
    )

    with tracer.span("slack.post_incident_brief", incident_id=alert.id) as out:
        post_result = slack_client.post_incident_brief(brief)
        out["output"] = post_result["mode"]
    tracer.log_reasoning("brief_posted", f"Incident brief posted via {post_result['mode']} Slack mode")

    with tracer.span("postmortem.generate", incident_id=alert.id) as out:
        pm = postmortem.generate_postmortem(brief, incident_id=alert.id)
        out["output"] = pm.generated_by
    tracer.log_reasoning("postmortem_generated", f"Postmortem generated via {pm.generated_by}")

    tracer.close()
    return brief, pm
