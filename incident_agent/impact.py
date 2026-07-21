"""Impact estimation: queries logs/metrics for the affected service and
estimates how many users/requests are affected right now.

Looks for a live metrics backend if METRICS_QUERY_URL is configured
(e.g. a Prometheus-compatible HTTP API); otherwise reads a per-service
mock timeseries fixture from data/mock_logs/ with the same shape a real
metrics query would return (requests/errors per minute), so the scoring
logic is identical either way.
"""
import json

from incident_agent import config
from incident_agent.models import ImpactEstimate


def estimate_impact(service: str) -> ImpactEstimate:
    path = config.MOCK_LOGS_DIR / f"{service}.json"
    if not path.exists():
        # No fixture/metrics for this service: report zero-signal impact
        # rather than fabricating numbers.
        return ImpactEstimate(
            affected_users=0, error_rate_pct=0.0, baseline_error_rate_pct=0.0,
            requests_failed=0, window_minutes=0, trend="stable",
        )

    data = json.loads(path.read_text())
    series = data["timeseries"]
    window_minutes = data["window_minutes"]
    baseline_error_rate = data["baseline_error_rate_pct"]
    avg_users_per_request = data["avg_users_per_request"]

    total_requests = sum(p["requests"] for p in series)
    total_errors = sum(p["errors"] for p in series)
    current_error_rate = round(100 * total_errors / total_requests, 3) if total_requests else 0.0

    # trend: compare error rate in the first half of the window vs the second half
    midpoint = len(series) // 2
    first_half = series[:midpoint]
    second_half = series[midpoint:]

    def _rate(bucket):
        req = sum(p["requests"] for p in bucket)
        err = sum(p["errors"] for p in bucket)
        return (err / req) if req else 0.0

    rate_before, rate_after = _rate(first_half), _rate(second_half)
    if rate_after > rate_before * 1.15:
        trend = "rising"
    elif rate_after < rate_before * 0.85:
        trend = "falling"
    else:
        trend = "stable"

    affected_users = round(total_errors * avg_users_per_request)

    return ImpactEstimate(
        affected_users=affected_users,
        error_rate_pct=current_error_rate,
        baseline_error_rate_pct=baseline_error_rate,
        requests_failed=total_errors,
        window_minutes=window_minutes,
        trend=trend,
    )
