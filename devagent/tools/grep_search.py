"""Grep tool — search file contents by pattern."""

from __future__ import annotations

import re
from pathlib import Path

from devagent.tools.base import Tool, ToolResult


class GrepTool(Tool):
    name = "Grep"
    description = (
        "Search file contents for a pattern (regex or literal string). "
        "Returns matching lines with file paths and line numbers. "
        "Useful for finding function definitions, usages, and references."
    )
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": "Search pattern (regex supported).",
            },
            "path": {
                "type": "string",
                "description": "Directory or file to search in. Defaults to working directory.",
            },
            "include": {
                "type": "string",
                "description": "Glob pattern for files to include (e.g., '*.py').",
            },
            "max_results": {
                "type": "integer",
                "description": "Maximum number of matches to return. Default: 50.",
            },
        },
        "required": ["pattern"],
    }
    is_read_only = True
    is_local_only = True

    SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
    BINARY_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".tar", ".gz", ".exe", ".bin"}

    def __init__(self, working_dir: str = "."):
        self._working_dir = Path(working_dir).resolve()

    async def execute(
        self,
        pattern: str,
        path: str | None = None,
        include: str | None = None,
        max_results: int = 50,
    ) -> ToolResult:
        search_path = Path(path).resolve() if path else self._working_dir

        try:
            regex = re.compile(pattern, re.IGNORECASE)
        except re.error as e:
            return ToolResult.failure(f"Invalid regex: {e}")

        results = []

        try:
            if search_path.is_file():
                files = [search_path]
            else:
                glob_pattern = include or "**/*"
                files = [
                    f for f in search_path.glob(glob_pattern)
                    if f.is_file()
                    and not any(part in self.SKIP_DIRS for part in f.parts)
                    and f.suffix not in self.BINARY_EXTENSIONS
                ]

            for file_path in files:
                if len(results) >= max_results:
                    break
                try:
                    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                        for line_num, line in enumerate(f, 1):
                            if regex.search(line):
                                try:
                                    rel = file_path.relative_to(self._working_dir)
                                except ValueError:
                                    rel = file_path
                                results.append(f"{rel}:{line_num}: {line.rstrip()}")
                                if len(results) >= max_results:
                                    break
                except (PermissionError, UnicodeDecodeError):
                    continue

            if not results:
                return ToolResult.success(f"No matches for '{pattern}'")

            output = "\n".join(results)
            truncated = len(results) >= max_results
            if truncated:
                output += f"\n\n[Showing first {max_results} matches]"

            return ToolResult.success(output, count=len(results), truncated=truncated)

        except Exception as e:
            return ToolResult.failure(f"Grep error: {e}")
