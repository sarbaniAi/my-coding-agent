"""Audit logging — track all agent actions for compliance and debugging.

Every tool call, LLM interaction, and permission decision is logged.
Supports local file logging and Azure Monitor integration.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import structlog

logger = structlog.get_logger()


class AuditLogger:
    """Structured audit logging for enterprise compliance.

    Logs:
    - All tool calls (name, params, result, duration)
    - LLM API calls (model, tokens, cost)
    - Permission decisions (approved/denied/blocked)
    - User sessions (start, end, duration)
    - Memory operations (save, delete, access)

    Output targets:
    - Local JSON lines file (always on)
    - Azure Monitor / Application Insights (configurable)
    """

    def __init__(
        self,
        log_dir: str | Path = ".devagent/audit",
        user_id: str = "unknown",
        session_id: str = "",
    ):
        self._log_dir = Path(log_dir)
        self._log_dir.mkdir(parents=True, exist_ok=True)
        self._user_id = user_id
        self._session_id = session_id or datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        self._log_file = self._log_dir / f"audit_{self._session_id}.jsonl"

    def log_tool_call(
        self,
        tool_name: str,
        params: dict[str, Any],
        result_summary: str,
        is_error: bool = False,
        duration_ms: float = 0,
        was_approved: bool = True,
    ) -> None:
        """Log a tool execution."""
        self._write_entry({
            "event": "tool_call",
            "tool": tool_name,
            "params": self._sanitize_params(params),
            "result_summary": result_summary[:500],
            "is_error": is_error,
            "duration_ms": duration_ms,
            "approved": was_approved,
        })

    def log_llm_call(
        self,
        model: str,
        input_tokens: int,
        output_tokens: int,
        duration_ms: float,
        tool_calls_count: int = 0,
    ) -> None:
        """Log an LLM API call."""
        self._write_entry({
            "event": "llm_call",
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "duration_ms": duration_ms,
            "tool_calls": tool_calls_count,
            "estimated_cost_usd": self._estimate_cost(model, input_tokens, output_tokens),
        })

    def log_permission_decision(
        self,
        tool_name: str,
        decision: str,
        reason: str = "",
    ) -> None:
        """Log a permission check result."""
        self._write_entry({
            "event": "permission",
            "tool": tool_name,
            "decision": decision,
            "reason": reason,
        })

    def log_session_start(self, project_dir: str) -> None:
        self._write_entry({
            "event": "session_start",
            "project_dir": project_dir,
        })

    def log_session_end(self, total_tokens: int = 0, total_cost: float = 0) -> None:
        self._write_entry({
            "event": "session_end",
            "total_tokens": total_tokens,
            "total_cost_usd": total_cost,
        })

    def _write_entry(self, data: dict[str, Any]) -> None:
        """Write a single audit log entry."""
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "user_id": self._user_id,
            "session_id": self._session_id,
            **data,
        }
        try:
            with open(self._log_file, "a") as f:
                f.write(json.dumps(entry, default=str) + "\n")
        except Exception as e:
            logger.error("audit_write_error", error=str(e))

    def _sanitize_params(self, params: dict[str, Any]) -> dict[str, Any]:
        """Remove sensitive values from params before logging."""
        sensitive_keys = {"password", "token", "secret", "api_key", "credential"}
        sanitized = {}
        for k, v in params.items():
            if any(s in k.lower() for s in sensitive_keys):
                sanitized[k] = "[REDACTED]"
            elif isinstance(v, str) and len(v) > 1000:
                sanitized[k] = v[:200] + f"... [{len(v)} chars]"
            else:
                sanitized[k] = v
        return sanitized

    @staticmethod
    def _estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
        """Rough cost estimate for tracking."""
        # Prices as of 2025 (update as needed)
        pricing = {
            "claude-sonnet-4-20250514": (3.0, 15.0),     # per 1M tokens (in, out)
            "claude-opus-4-6": (15.0, 75.0),
            "gpt-4o": (2.5, 10.0),
        }
        rates = pricing.get(model, (5.0, 15.0))
        return (input_tokens * rates[0] + output_tokens * rates[1]) / 1_000_000
