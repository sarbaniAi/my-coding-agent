"""Permission management — control which tools the agent can use.

Permission modes:
- ask:       Prompt for every tool call
- read-only: Auto-approve read-only tools, ask for writes
- local:     Auto-approve local operations, ask for remote
- autonomous: Auto-approve everything (dev/testing only)

Additional controls:
- allow_list: Always auto-approve these tools
- deny_list:  Always block these tools
- confirm_patterns: Bash commands that require explicit confirmation
"""

from __future__ import annotations

from enum import Enum
from typing import Any


# Tools classified as read-only (never modify state)
READ_ONLY_TOOLS = {"ReadFile", "Glob", "Grep"}

# Tools that are local-only (don't touch remote systems)
LOCAL_TOOLS = {"ReadFile", "WriteFile", "EditFile", "Glob", "Grep", "Bash"}

# Tools that interact with remote systems
REMOTE_TOOLS = {"GitHub", "AzureDevOps"}


class PermissionMode(Enum):
    ASK = "ask"
    READ_ONLY = "read-only"
    LOCAL = "local"
    AUTONOMOUS = "autonomous"


class PermissionManager:
    """Controls tool execution permissions.

    Evaluates whether a tool call should be auto-approved, require user
    confirmation, or be blocked entirely.
    """

    def __init__(
        self,
        mode: PermissionMode = PermissionMode.LOCAL,
        allow_list: list[str] | None = None,
        deny_list: list[str] | None = None,
    ):
        self.mode = mode
        self._allow_list = set(allow_list or [])
        self._deny_list = set(deny_list or [])

    def is_auto_approved(self, tool_name: str, params: dict[str, Any] | None = None) -> bool:
        """Check if a tool call is automatically approved.

        Returns True if the tool can execute without user confirmation.
        Returns False if the user must be prompted.
        """
        # Explicit deny list always blocks
        if tool_name in self._deny_list:
            return False

        # Explicit allow list always approves
        if tool_name in self._allow_list:
            return True

        # Check by mode
        if self.mode == PermissionMode.AUTONOMOUS:
            return True
        elif self.mode == PermissionMode.ASK:
            return False
        elif self.mode == PermissionMode.READ_ONLY:
            return tool_name in READ_ONLY_TOOLS
        elif self.mode == PermissionMode.LOCAL:
            if tool_name in READ_ONLY_TOOLS:
                return True
            if tool_name in LOCAL_TOOLS:
                # For Bash, check if the command needs confirmation
                if tool_name == "Bash" and params:
                    from devagent.tools.bash import BashTool
                    bash = BashTool()
                    if bash.needs_confirmation(params.get("command", "")):
                        return False
                return True
            return False

        return False

    def is_blocked(self, tool_name: str) -> bool:
        """Check if a tool is permanently blocked."""
        return tool_name in self._deny_list

    def add_to_allow_list(self, tool_name: str) -> None:
        self._allow_list.add(tool_name)
        self._deny_list.discard(tool_name)

    def add_to_deny_list(self, tool_name: str) -> None:
        self._deny_list.add(tool_name)
        self._allow_list.discard(tool_name)

    def set_mode(self, mode: PermissionMode) -> None:
        self.mode = mode
