"""Structured tracing: every tool call and reasoning step in the agent
pipeline is logged as a JSON line, both to stdout and to traces.jsonl, so a
run can be replayed and audited step by step."""
import functools
import json
import time
import uuid
from contextlib import contextmanager

from incident_agent.config import TRACE_LOG_PATH


class Tracer:
    def __init__(self, incident_id: str):
        self.incident_id = incident_id
        self._file = open(TRACE_LOG_PATH, "a", encoding="utf-8")

    def _emit(self, event: dict):
        event = {"ts": time.time(), "incident_id": self.incident_id, **event}
        line = json.dumps(event, default=str)
        print(f"[trace] {line}")
        self._file.write(line + "\n")
        self._file.flush()

    def log_reasoning(self, step: str, detail: str):
        self._emit({"type": "reasoning", "step": step, "detail": detail})

    @contextmanager
    def span(self, tool_name: str, **input_summary):
        call_id = uuid.uuid4().hex[:8]
        start = time.time()
        self._emit({
            "type": "tool_call_start",
            "call_id": call_id,
            "tool": tool_name,
            "input": input_summary,
        })
        result = {}
        try:
            yield result
            self._emit({
                "type": "tool_call_end",
                "call_id": call_id,
                "tool": tool_name,
                "duration_ms": round((time.time() - start) * 1000, 2),
                "status": "ok",
                "output": result.get("output"),
            })
        except Exception as exc:
            self._emit({
                "type": "tool_call_end",
                "call_id": call_id,
                "tool": tool_name,
                "duration_ms": round((time.time() - start) * 1000, 2),
                "status": "error",
                "error": str(exc),
            })
            raise

    def close(self):
        self._file.close()
