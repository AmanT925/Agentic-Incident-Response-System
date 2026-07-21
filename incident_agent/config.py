"""Central configuration. Every external integration degrades to a local
mock when its credentials/env vars are absent, so the whole pipeline runs
end-to-end with zero API keys."""
import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
RUNBOOKS_DIR = DATA_DIR / "runbooks"
MOCK_REPO_DIR = DATA_DIR / "mock_repo"
MOCK_LOGS_DIR = DATA_DIR / "mock_logs"
TRACE_LOG_PATH = ROOT_DIR / "traces.jsonl"

# --- LLM (Anthropic) ---
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5")
LLM_AVAILABLE = bool(ANTHROPIC_API_KEY)

# --- Slack ---
SLACK_WEBHOOK_URL = os.environ.get("SLACK_WEBHOOK_URL", "")
SLACK_AVAILABLE = bool(SLACK_WEBHOOK_URL)

# --- GitHub ---
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
GITHUB_REPO = os.environ.get("GITHUB_REPO", "")  # "owner/name"
GITHUB_AVAILABLE = bool(GITHUB_TOKEN and GITHUB_REPO)

# --- Vector DB (pgvector) ---
DATABASE_URL = os.environ.get("DATABASE_URL", "")
PGVECTOR_AVAILABLE = bool(DATABASE_URL)

EMBEDDING_MODEL_NAME = os.environ.get("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
