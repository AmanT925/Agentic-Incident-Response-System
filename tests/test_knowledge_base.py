from incident_agent.knowledge_base import KnowledgeBase


def test_search_returns_semantically_closest_runbook_not_keyword_match():
    kb = KnowledgeBase()
    kb.index_directory()

    # Query shares almost no literal keywords with the runbook title/body,
    # but is semantically about the same failure mode.
    results = kb.search(
        "checkout is throwing type errors mixing money types after a deploy", top_k=1
    )
    assert results
    assert "checkout-type-errors" in results[0].path
    assert results[0].similarity > 0.2


def test_search_distinguishes_unrelated_topics():
    kb = KnowledgeBase()
    kb.index_directory()

    results = kb.search("users are getting logged out with 401s after key rotation", top_k=1)
    assert "auth-token-expiry" in results[0].path
