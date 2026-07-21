"""Shared dataclasses passed between pipeline stages."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Alert:
    id: str
    service: str
    title: str
    error_signature: str          # e.g. exception type + message
    stack_frames: list[str]       # file paths / functions pulled from the trace
    severity: str                 # "critical" | "high" | "medium" | "low"
    fired_at: datetime
    raw: dict = field(default_factory=dict)


@dataclass
class Commit:
    sha: str
    author: str
    message: str
    committed_at: datetime
    files_changed: list[str]
    diff: str
    deploy_at: Optional[datetime] = None


@dataclass
class CommitScore:
    commit: Commit
    score: float
    reasons: list[str]


@dataclass
class CorrelationResult:
    ranked_commits: list[CommitScore]

    @property
    def top_suspect(self) -> Optional[CommitScore]:
        return self.ranked_commits[0] if self.ranked_commits else None


@dataclass
class RunbookMatch:
    title: str
    path: str
    snippet: str
    similarity: float


@dataclass
class ImpactEstimate:
    affected_users: int
    error_rate_pct: float
    baseline_error_rate_pct: float
    requests_failed: int
    window_minutes: int
    trend: str  # "rising" | "stable" | "falling"


@dataclass
class IncidentBrief:
    alert: Alert
    correlation: CorrelationResult
    runbooks: list[RunbookMatch]
    impact: ImpactEstimate
    summary: str


@dataclass
class Postmortem:
    incident_id: str
    title: str
    markdown: str
    generated_by: str  # "llm" | "template"
