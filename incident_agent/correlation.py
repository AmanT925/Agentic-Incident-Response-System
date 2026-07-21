"""Commit correlation: ranks recent commits by how likely each is to be the
root cause of an alert.

This inspects real commit content, not just "closest timestamp wins":
  - file overlap between the commit's changed files and the alert's stack
    frames
  - lexical overlap between the commit diff/message and the error signature
    (e.g. a TypeError mentioning Decimal/float should surface a diff that
    touches Decimal/float arithmetic)
  - deploy proximity to the alert, as a secondary signal, decayed
    exponentially rather than a hard cutoff

Each of these contributes a weighted, explainable score with reasons
attached, so the output is auditable rather than a black-box number.
"""
import math
import re
from datetime import datetime

from incident_agent.models import Alert, Commit, CommitScore, CorrelationResult

_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "def",
    "import", "return", "self", "none", "true", "false",
}


def _tokenize(text: str) -> set[str]:
    return {w.lower() for w in _WORD_RE.findall(text) if w.lower() not in _STOPWORDS}


def _file_overlap_score(commit: Commit, stack_frames: list[str]) -> tuple[float, list[str]]:
    reasons = []
    if not stack_frames:
        return 0.0, reasons
    stack_basenames = {f.split("/")[-1] for f in stack_frames}
    hits = 0
    for changed in commit.files_changed:
        changed_basename = changed.split("/")[-1]
        if changed in stack_frames or changed_basename in stack_basenames:
            hits += 1
            reasons.append(f"touches {changed}, which appears in the stack trace")
    if hits == 0:
        return 0.0, reasons
    return min(1.0, hits / max(1, len(stack_frames))), reasons


def _lexical_overlap_score(commit: Commit, error_signature: str) -> tuple[float, list[str]]:
    error_tokens = _tokenize(error_signature)
    if not error_tokens:
        return 0.0, []
    commit_tokens = _tokenize(commit.message) | _tokenize(commit.diff)
    shared = error_tokens & commit_tokens
    if not shared:
        return 0.0, []
    score = min(1.0, len(shared) / len(error_tokens))
    reason = f"diff/message shares terms with error signature: {', '.join(sorted(shared))}"
    return score, [reason]


def _deploy_proximity_score(commit: Commit, fired_at: datetime) -> tuple[float, list[str]]:
    anchor = commit.deploy_at or commit.committed_at
    delta_minutes = abs((fired_at - anchor).total_seconds()) / 60.0
    # exponential decay, half-life of 20 minutes
    score = math.exp(-delta_minutes / 20.0)
    reason = f"deployed {delta_minutes:.0f} min before alert fired"
    return score, [reason]


WEIGHTS = {
    "file_overlap": 0.5,
    "lexical_overlap": 0.35,
    "deploy_proximity": 0.15,
}


def correlate(alert: Alert, commits: list[Commit]) -> CorrelationResult:
    scored: list[CommitScore] = []
    for commit in commits:
        file_score, file_reasons = _file_overlap_score(commit, alert.stack_frames)
        lex_score, lex_reasons = _lexical_overlap_score(commit, alert.error_signature)
        time_score, time_reasons = _deploy_proximity_score(commit, alert.fired_at)

        total = (
            WEIGHTS["file_overlap"] * file_score
            + WEIGHTS["lexical_overlap"] * lex_score
            + WEIGHTS["deploy_proximity"] * time_score
        )
        reasons = file_reasons + lex_reasons + time_reasons
        scored.append(CommitScore(commit=commit, score=round(total, 4), reasons=reasons))

    scored.sort(key=lambda cs: cs.score, reverse=True)
    return CorrelationResult(ranked_commits=scored)
