"""Conversation context management with token-aware truncation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ConversationTurn:
    """A single turn in the conversation."""
    role: str
    content: Any
    token_estimate: int = 0


class ConversationManager:
    """Manages conversation history with automatic context window management.

    Handles:
    - Message history accumulation
    - Token-aware truncation (keeps system prompt + recent messages)
    - Tool call/result pairing
    - Context compression for long conversations
    """

    def __init__(self, max_context_tokens: int = 180_000):
        self._turns: list[ConversationTurn] = []
        self._max_tokens = max_context_tokens
        self._system_prompt: str = ""

    def set_system_prompt(self, prompt: str) -> None:
        self._system_prompt = prompt

    def add_user_message(self, content: str) -> None:
        self._turns.append(ConversationTurn(
            role="user",
            content=content,
            token_estimate=len(content) // 4,
        ))

    def add_assistant_message(self, content: Any) -> None:
        estimate = len(str(content)) // 4 if content else 0
        self._turns.append(ConversationTurn(
            role="assistant",
            content=content,
            token_estimate=estimate,
        ))

    def add_tool_result(self, tool_use_id: str, content: str) -> None:
        self._turns.append(ConversationTurn(
            role="user",
            content=[{
                "type": "tool_result",
                "tool_use_id": tool_use_id,
                "content": content,
            }],
            token_estimate=len(content) // 4,
        ))

    def get_messages(self) -> list[dict]:
        """Build the message list for the LLM, with truncation if needed."""
        self._truncate_if_needed()
        return [{"role": t.role, "content": t.content} for t in self._turns]

    @property
    def system_prompt(self) -> str:
        return self._system_prompt

    @property
    def total_tokens_estimate(self) -> int:
        system_tokens = len(self._system_prompt) // 4
        turn_tokens = sum(t.token_estimate for t in self._turns)
        return system_tokens + turn_tokens

    def _truncate_if_needed(self) -> None:
        """Remove oldest turns (keeping first user message) if context too large."""
        while self.total_tokens_estimate > self._max_tokens and len(self._turns) > 2:
            # Keep the first turn (initial user request) and remove the second oldest
            self._turns.pop(1)

    def clear(self) -> None:
        """Reset conversation history."""
        self._turns.clear()
