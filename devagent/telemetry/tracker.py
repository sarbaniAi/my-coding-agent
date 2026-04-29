"""Usage tracking — per-user token usage, costs, and analytics.

Stores metrics locally and optionally syncs to Azure Cosmos DB
for centralized dashboards and cost allocation.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class UsageTracker:
    """Track per-user LLM usage and costs."""

    def __init__(self, data_dir: str = ".devagent/telemetry", user_id: str = "default"):
        self._data_dir = Path(data_dir)
        self._data_dir.mkdir(parents=True, exist_ok=True)
        self._user_id = user_id
        self._session_file = self._data_dir / f"usage_{datetime.now(timezone.utc).strftime('%Y%m')}.jsonl"

        # Session accumulators
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.total_cost_usd = 0.0
        self.total_tool_calls = 0
        self.total_llm_calls = 0

    def record_llm_call(
        self,
        model: str,
        input_tokens: int,
        output_tokens: int,
        duration_ms: float,
    ) -> None:
        """Record a single LLM API call."""
        cost = self._calculate_cost(model, input_tokens, output_tokens)

        self.total_input_tokens += input_tokens
        self.total_output_tokens += output_tokens
        self.total_cost_usd += cost
        self.total_llm_calls += 1

        self._append({
            "type": "llm_call",
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": round(cost, 6),
            "duration_ms": duration_ms,
        })

    def record_tool_call(self, tool_name: str, duration_ms: float) -> None:
        self.total_tool_calls += 1
        self._append({
            "type": "tool_call",
            "tool": tool_name,
            "duration_ms": duration_ms,
        })

    def get_session_summary(self) -> dict[str, Any]:
        return {
            "user_id": self._user_id,
            "llm_calls": self.total_llm_calls,
            "tool_calls": self.total_tool_calls,
            "input_tokens": self.total_input_tokens,
            "output_tokens": self.total_output_tokens,
            "total_tokens": self.total_input_tokens + self.total_output_tokens,
            "cost_usd": round(self.total_cost_usd, 4),
        }

    def _append(self, data: dict) -> None:
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "user_id": self._user_id,
            **data,
        }
        with open(self._session_file, "a") as f:
            f.write(json.dumps(entry) + "\n")

    @staticmethod
    def _calculate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
        pricing = {
            "claude-sonnet-4-20250514": (3.0, 15.0),
            "claude-opus-4-6": (15.0, 75.0),
            "gpt-4o": (2.5, 10.0),
            "gpt-4o-mini": (0.15, 0.6),
        }
        rates = pricing.get(model, (5.0, 15.0))
        return (input_tokens * rates[0] + output_tokens * rates[1]) / 1_000_000
