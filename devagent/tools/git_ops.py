"""GitOps tool — git operations for the agent."""

from __future__ import annotations

import asyncio
from pathlib import Path

from devagent.tools.base import Tool, ToolResult


class GitOpsTool(Tool):
    name = "GitOps"
    description = (
        "Perform git operations: status, diff, log, add, commit, branch, checkout. "
        "Wraps common git commands with safety checks. "
        "Dangerous operations (force push, hard reset) are blocked by default."
    )
    parameters = {
        "type": "object",
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["status", "diff", "log", "add", "commit", "branch", "checkout",
                         "stash", "pull", "push", "show"],
                "description": "Git operation to perform.",
            },
            "args": {
                "type": "string",
                "description": "Additional arguments for the git command.",
            },
        },
        "required": ["operation"],
    }
    is_read_only = False
    is_local_only = True

    # Operations that are read-only and auto-approved
    READ_OPS = {"status", "diff", "log", "branch", "show"}
    # Operations that require confirmation
    CONFIRM_OPS = {"push", "commit"}
    # Blocked flags
    BLOCKED_FLAGS = {"--force", "-f", "--hard", "--no-verify"}

    def __init__(self, working_dir: str = "."):
        self._working_dir = Path(working_dir).resolve()

    async def execute(self, operation: str, args: str = "") -> ToolResult:
        # Security: check for blocked flags
        for flag in self.BLOCKED_FLAGS:
            if flag in args:
                return ToolResult.failure(
                    f"Blocked: '{flag}' is not allowed for safety. "
                    f"If you need this, use the Bash tool with explicit user confirmation."
                )

        command = f"git {operation} {args}".strip()

        try:
            process = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(self._working_dir),
            )
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)

            output = stdout.decode("utf-8", errors="replace")
            errors = stderr.decode("utf-8", errors="replace")

            if process.returncode != 0:
                return ToolResult(
                    output=output + errors,
                    error=f"git {operation} failed (exit {process.returncode})",
                    is_error=True,
                )

            full_output = output
            if errors:
                full_output += f"\n{errors}"

            return ToolResult.success(full_output.strip())

        except asyncio.TimeoutError:
            return ToolResult.failure(f"git {operation} timed out after 30s")
        except Exception as e:
            return ToolResult.failure(f"git error: {e}")
