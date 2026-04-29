"""Agent event types for streaming output to the UI."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class EventType(Enum):
    """Types of events the agent can emit."""
    TEXT = "text"                          # Text output from the LLM
    TOOL_CALL = "tool_call"               # Agent wants to call a tool
    TOOL_RESULT = "tool_result"           # Result of a tool execution
    PERMISSION_REQUEST = "permission"     # Needs user approval for a tool
    ERROR = "error"                       # An error occurred
    STATUS = "status"                     # Status update (thinking, planning)
    DONE = "done"                         # Agent has finished its turn
    MEMORY_SAVE = "memory_save"           # Agent saved a memory


@dataclass
class AgentEvent:
    """An event emitted by the agent during execution."""

    type: EventType
    data: Any = None
    metadata: dict = field(default_factory=dict)

    # For permission requests — the UI sets this to approve/deny
    _response: bool | None = None

    def approve(self) -> None:
        self._response = True

    def deny(self) -> None:
        self._response = False

    @property
    def is_approved(self) -> bool | None:
        return self._response
