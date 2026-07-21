from incident_agent.impact import estimate_impact


def test_checkout_service_impact_matches_fixture():
    result = estimate_impact("checkout-service")
    assert result.requests_failed == sum([5, 4, 6, 5, 7, 4, 6, 5, 8, 42, 190, 410, 520, 610, 640])
    assert result.trend == "rising"
    assert result.affected_users > 0
    assert result.error_rate_pct > result.baseline_error_rate_pct


def test_unknown_service_returns_zero_signal():
    result = estimate_impact("nonexistent-service")
    assert result.affected_users == 0
    assert result.trend == "stable"
