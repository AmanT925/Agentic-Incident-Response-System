from datetime import datetime, timedelta, timezone

from incident_agent.correlation import correlate
from incident_agent.models import Alert, Commit


def _alert(**overrides):
    defaults = dict(
        id="a1",
        service="checkout-service",
        title="Checkout failing",
        error_signature="TypeError: unsupported operand type(s) for *: 'decimal.Decimal' and 'float'",
        stack_frames=["services/checkout/pricing.py"],
        severity="critical",
        fired_at=datetime(2026, 7, 20, 14, 20, tzinfo=timezone.utc),
    )
    defaults.update(overrides)
    return Alert(**defaults)


def _commit(**overrides):
    defaults = dict(
        sha="deadbeef",
        author="someone",
        message="unrelated change",
        committed_at=datetime(2026, 7, 20, 10, 0, tzinfo=timezone.utc),
        files_changed=["unrelated/file.py"],
        diff="",
        deploy_at=datetime(2026, 7, 20, 10, 5, tzinfo=timezone.utc),
    )
    defaults.update(overrides)
    return Commit(**defaults)


def test_commit_touching_stack_frame_and_matching_terms_ranks_first():
    alert = _alert()
    suspect = _commit(
        sha="a1b2c3d",
        message="Refactor checkout total calculation to use Decimal instead of float",
        files_changed=["services/checkout/pricing.py"],
        diff="- total = 0.0\n+ total = Decimal('0')",
        deploy_at=datetime(2026, 7, 20, 14, 15, tzinfo=timezone.utc),
    )
    decoy = _commit(sha="e4f5g6h", deploy_at=datetime(2026, 7, 20, 9, 45, tzinfo=timezone.utc))

    result = correlate(alert, [decoy, suspect])

    assert result.top_suspect.commit.sha == "a1b2c3d"
    assert result.top_suspect.score > result.ranked_commits[1].score
    assert result.top_suspect.reasons  # explainable, not a black box


def test_no_commits_returns_no_suspect():
    result = correlate(_alert(), [])
    assert result.top_suspect is None


def test_deploy_proximity_alone_is_not_enough_to_win():
    alert = _alert()
    # Deployed right before the alert but touches nothing relevant and shares no terms.
    close_but_irrelevant = _commit(
        sha="close1",
        message="Update README with local dev setup instructions",
        files_changed=["README.md"],
        deploy_at=datetime(2026, 7, 20, 14, 19, tzinfo=timezone.utc),
    )
    relevant_but_earlier = _commit(
        sha="a1b2c3d",
        message="Refactor checkout total calculation to use Decimal instead of float",
        files_changed=["services/checkout/pricing.py"],
        diff="- total = 0.0\n+ total = Decimal('0')",
        deploy_at=datetime(2026, 7, 20, 12, 0, tzinfo=timezone.utc),
    )

    result = correlate(alert, [close_but_irrelevant, relevant_but_earlier])
    assert result.top_suspect.commit.sha == "a1b2c3d"
