"""GitHub integration tool — PRs, issues, code review, actions."""

from __future__ import annotations

import asyncio
import json

from devagent.tools.base import Tool, ToolResult


class GitHubTool(Tool):
    name = "GitHub"
    description = (
        "Interact with GitHub: create/list PRs, read/comment on issues, "
        "check CI status, and review code. Uses the 'gh' CLI under the hood."
    )
    parameters = {
        "type": "object",
        "properties": {
            "operation": {
                "type": "string",
                "enum": [
                    "pr_create", "pr_list", "pr_view", "pr_review",
                    "issue_list", "issue_view", "issue_create", "issue_comment",
                    "run_list", "run_view",
                    "repo_view",
                ],
                "description": "GitHub operation to perform.",
            },
            "args": {
                "type": "string",
                "description": "Arguments for the gh command.",
            },
        },
        "required": ["operation"],
    }
    is_read_only = False
    is_local_only = False
    requires_confirmation = True

    # Operations that are read-only
    READ_OPS = {"pr_list", "pr_view", "issue_list", "issue_view", "run_list", "run_view", "repo_view"}

    # Map operations to gh commands
    CMD_MAP = {
        "pr_create": "gh pr create",
        "pr_list": "gh pr list",
        "pr_view": "gh pr view",
        "pr_review": "gh pr review",
        "issue_list": "gh issue list",
        "issue_view": "gh issue view",
        "issue_create": "gh issue create",
        "issue_comment": "gh issue comment",
        "run_list": "gh run list",
        "run_view": "gh run view",
        "repo_view": "gh repo view",
    }

    async def execute(self, operation: str, args: str = "") -> ToolResult:
        base_cmd = self.CMD_MAP.get(operation)
        if not base_cmd:
            return ToolResult.failure(f"Unknown GitHub operation: {operation}")

        command = f"{base_cmd} {args}".strip()

        try:
            process = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)

            output = stdout.decode("utf-8", errors="replace")
            errors = stderr.decode("utf-8", errors="replace")

            if process.returncode != 0:
                return ToolResult(
                    output=output + errors,
                    error=f"gh command failed (exit {process.returncode})",
                    is_error=True,
                )

            return ToolResult.success(output.strip())

        except asyncio.TimeoutError:
            return ToolResult.failure("GitHub command timed out")
        except FileNotFoundError:
            return ToolResult.failure(
                "GitHub CLI (gh) not found. Install it: https://cli.github.com/"
            )
