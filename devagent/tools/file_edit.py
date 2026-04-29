"""EditFile tool — surgical search-and-replace edits."""

from __future__ import annotations

from pathlib import Path

import aiofiles

from devagent.tools.base import Tool, ToolResult


class EditFileTool(Tool):
    name = "EditFile"
    description = (
        "Make surgical edits to an existing file using search-and-replace blocks. "
        "Each edit specifies an exact string to find and what to replace it with. "
        "More efficient than WriteFile for small changes to large files."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "File path to edit.",
            },
            "edits": {
                "type": "array",
                "description": "List of search-and-replace operations.",
                "items": {
                    "type": "object",
                    "properties": {
                        "search": {
                            "type": "string",
                            "description": "Exact string to find in the file.",
                        },
                        "replace": {
                            "type": "string",
                            "description": "String to replace the search match with.",
                        },
                    },
                    "required": ["search", "replace"],
                },
            },
        },
        "required": ["path", "edits"],
    }
    is_read_only = False
    is_local_only = True

    def __init__(self, working_dir: str = "."):
        self._working_dir = Path(working_dir).resolve()

    async def execute(self, path: str, edits: list[dict]) -> ToolResult:
        file_path = self._resolve_path(path)

        if not file_path.exists():
            return ToolResult.failure(f"File not found: {path}")
        if not self._is_safe_path(file_path):
            return ToolResult.failure(f"Access denied: {path} is outside working directory")

        try:
            async with aiofiles.open(file_path, "r", encoding="utf-8") as f:
                content = await f.read()

            original = content
            applied = 0
            failed = []

            for i, edit in enumerate(edits):
                search = edit["search"]
                replace = edit["replace"]

                if search not in content:
                    failed.append(f"Edit {i + 1}: search string not found")
                    continue

                # Replace only the first occurrence to be precise
                content = content.replace(search, replace, 1)
                applied += 1

            if applied == 0:
                return ToolResult.failure(
                    f"No edits applied. Failures: {'; '.join(failed)}"
                )

            async with aiofiles.open(file_path, "w", encoding="utf-8") as f:
                await f.write(content)

            msg = f"Applied {applied}/{len(edits)} edits to {path}"
            if failed:
                msg += f". Failures: {'; '.join(failed)}"

            return ToolResult.success(msg, edits_applied=applied, edits_failed=len(failed))

        except Exception as e:
            return ToolResult.failure(f"Error editing {path}: {e}")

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
