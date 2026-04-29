"""ReadFile tool — read file contents with line numbers."""

from __future__ import annotations

from pathlib import Path

import aiofiles

from devagent.tools.base import Tool, ToolResult


class ReadFileTool(Tool):
    name = "ReadFile"
    description = (
        "Read the contents of a file at the given path. "
        "Returns contents with line numbers. "
        "Use start_line/end_line to read specific sections of large files."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Absolute or relative file path to read.",
            },
            "start_line": {
                "type": "integer",
                "description": "Line number to start reading from (1-indexed). Optional.",
            },
            "end_line": {
                "type": "integer",
                "description": "Line number to stop reading at (inclusive). Optional.",
            },
        },
        "required": ["path"],
    }
    is_read_only = True
    is_local_only = True

    def __init__(self, working_dir: str = "."):
        self._working_dir = Path(working_dir).resolve()

    async def execute(self, path: str, start_line: int | None = None, end_line: int | None = None) -> ToolResult:
        file_path = self._resolve_path(path)

        if not file_path.exists():
            return ToolResult.failure(f"File not found: {path}")
        if not file_path.is_file():
            return ToolResult.failure(f"Not a file: {path}")
        if not self._is_safe_path(file_path):
            return ToolResult.failure(f"Access denied: {path} is outside working directory")

        try:
            async with aiofiles.open(file_path, "r", encoding="utf-8", errors="replace") as f:
                lines = await f.readlines()

            # Apply line range
            start = (start_line - 1) if start_line else 0
            end = end_line if end_line else len(lines)
            selected = lines[start:end]

            # Format with line numbers
            numbered = []
            for i, line in enumerate(selected, start=start + 1):
                numbered.append(f"{i:>6}\t{line}")

            output = "".join(numbered)
            return ToolResult.success(
                output,
                file_path=str(file_path),
                total_lines=len(lines),
                lines_shown=len(selected),
            )
        except Exception as e:
            return ToolResult.failure(f"Error reading {path}: {e}")

    def _resolve_path(self, path: str) -> Path:
        p = Path(path)
        if p.is_absolute():
            return p
        return (self._working_dir / p).resolve()

    def _is_safe_path(self, path: Path) -> bool:
        """Prevent directory traversal attacks."""
        try:
            path.resolve().relative_to(self._working_dir)
            return True
        except ValueError:
            return False
