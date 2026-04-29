"""Bash tool — execute shell commands with sandboxing."""

from __future__ import annotations

import asyncio
import os
import re
from pathlib import Path

from devagent.tools.base import Tool, ToolResult


# Dangerous command patterns that should be blocked
BLOCKED_PATTERNS = [
    r"rm\s+-rf\s+/(?!\w)",          # rm -rf /
    r"rm\s+-rf\s+~",                 # rm -rf ~
    r"mkfs\.",                        # filesystem format
    r"dd\s+if=.*of=/dev/",           # disk overwrite
    r":()\s*{\s*:\|:&\s*};\s*:",     # fork bomb
    r"curl.*\|\s*(ba)?sh",           # pipe-to-shell
    r"wget.*\|\s*(ba)?sh",           # pipe-to-shell
    r"chmod\s+-R\s+777\s+/",        # recursive 777 on root
    r">\s*/dev/sd[a-z]",            # write to raw disk
]

# Commands that require user confirmation
CONFIRM_PATTERNS = [
    r"rm\s+-rf",                     # any recursive delete
    r"git\s+push.*--force",          # force push
    r"git\s+reset\s+--hard",         # hard reset
    r"docker\s+system\s+prune",      # docker cleanup
    r"kubectl\s+delete",             # k8s delete
    r"DROP\s+TABLE",                 # SQL drop
    r"DROP\s+DATABASE",              # SQL drop
]


class BashTool(Tool):
    name = "Bash"
    description = (
        "Execute a shell command and return its output (stdout + stderr). "
        "Use for system commands, git operations, running tests, installing packages, etc. "
        "Commands run in the project's working directory."
    )
    parameters = {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "The shell command to execute.",
            },
            "timeout": {
                "type": "integer",
                "description": "Timeout in seconds. Default: 120.",
            },
        },
        "required": ["command"],
    }
    is_read_only = False
    is_local_only = True

    def __init__(self, working_dir: str = ".", env_allowlist: list[str] | None = None):
        self._working_dir = Path(working_dir).resolve()
        self._env_allowlist = env_allowlist

    async def execute(self, command: str, timeout: int = 120) -> ToolResult:
        # Security: block dangerous commands
        block_reason = self._check_blocked(command)
        if block_reason:
            return ToolResult.failure(f"BLOCKED: {block_reason}")

        # Build safe environment
        env = self._build_env()

        try:
            process = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(self._working_dir),
                env=env,
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(), timeout=timeout
            )

            stdout_str = stdout.decode("utf-8", errors="replace")
            stderr_str = stderr.decode("utf-8", errors="replace")

            output = stdout_str
            if stderr_str:
                output += f"\n[stderr]\n{stderr_str}"

            if process.returncode != 0:
                return ToolResult(
                    output=output,
                    error=f"Command exited with code {process.returncode}",
                    is_error=True,
                    metadata={"exit_code": process.returncode},
                )

            return ToolResult.success(
                output,
                exit_code=process.returncode,
            )

        except asyncio.TimeoutError:
            process.kill()
            return ToolResult.failure(f"Command timed out after {timeout}s: {command}")
        except Exception as e:
            return ToolResult.failure(f"Error executing command: {e}")

    def _check_blocked(self, command: str) -> str | None:
        """Check if a command matches any blocked pattern."""
        for pattern in BLOCKED_PATTERNS:
            if re.search(pattern, command, re.IGNORECASE):
                return f"Command matches blocked pattern: {pattern}"
        return None

    def needs_confirmation(self, command: str) -> bool:
        """Check if a command should require user confirmation."""
        return any(re.search(p, command, re.IGNORECASE) for p in CONFIRM_PATTERNS)

    def _build_env(self) -> dict[str, str]:
        """Build a safe environment for command execution."""
        env = os.environ.copy()
        if self._env_allowlist:
            env = {k: v for k, v in env.items() if k in self._env_allowlist}
            env["PATH"] = os.environ.get("PATH", "/usr/bin:/bin")
            env["HOME"] = os.environ.get("HOME", "")
        return env
