"""WriteFile tool — create or overwrite files."""

from __future__ import annotations

from pathlib import Path

import aiofiles

from devagent.tools.base import Tool, ToolResult


class WriteFileTool(Tool):
    name = "WriteFile"
    description = (
        "Create a new file or completely overwrite an existing file. "
        "Use EditFile for surgical modifications to existing files."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "File path to write to.",
            },
            "content": {
                "type": "string",
                "description": "The full content to write to the file.",
            },
        },
        "required": ["path", "content"],
    }
    is_read_only = False
    is_local_only = True
    requires_confirmation = True

    def __init__(self, working_dir: str = "."):
        self._working_dir = Path(working_dir).resolve()

    async def execute(self, path: str, content: str) -> ToolResult:
        file_path = self._resolve_path(path)

        if not self._is_safe_path(file_path):
            return ToolResult.failure(f"Access denied: {path} is outside working directory")

        try:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            async with aiofiles.open(file_path, "w", encoding="utf-8") as f:
                await f.write(content)

            lines = content.count("\n") + (1 if content and not content.endswith("\n") else 0)
            return ToolResult.success(
                f"Successfully wrote {lines} lines to {path}",
                file_path=str(file_path),
                lines_written=lines,
            )
        except Exception as e:
            return ToolResult.failure(f"Error writing {path}: {e}")

    def _resolve_path(self, path: str) -> Path:
        p = Path(path)
        if p.is_absolute():
            return p
        return (self._working_dir / p).resolve()

    def _is_safe_path(self, path: Path) -> bool:
        try:
            path.resolve().relative_to(self._working_dir)
            return True
        except ValueError:
            return False
