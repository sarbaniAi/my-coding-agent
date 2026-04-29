"""Glob tool — find files by pattern."""

from __future__ import annotations

from pathlib import Path

from devagent.tools.base import Tool, ToolResult


class GlobTool(Tool):
    name = "Glob"
    description = (
        "Find files matching a glob pattern. "
        "Supports patterns like '**/*.py', 'src/**/*.ts', '*.json'. "
        "Results are sorted by modification time (newest first)."
    )
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": "Glob pattern to match (e.g., '**/*.py').",
            },
            "path": {
                "type": "string",
                "description": "Directory to search in. Defaults to working directory.",
            },
        },
        "required": ["pattern"],
    }
    is_read_only = True
    is_local_only = True

    # Directories to always skip
    SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".tox", "dist", "build"}

    def __init__(self, working_dir: str = "."):
        self._working_dir = Path(working_dir).resolve()

    async def execute(self, pattern: str, path: str | None = None) -> ToolResult:
        search_dir = Path(path).resolve() if path else self._working_dir

        if not search_dir.exists():
            return ToolResult.failure(f"Directory not found: {search_dir}")

        try:
            matches = []
            for match in search_dir.glob(pattern):
                # Skip hidden/unwanted directories
                if any(part in self.SKIP_DIRS for part in match.parts):
                    continue
                if match.is_file():
                    try:
                        rel = match.relative_to(self._working_dir)
                        mtime = match.stat().st_mtime
                        matches.append((str(rel), mtime))
                    except ValueError:
                        matches.append((str(match), match.stat().st_mtime))

            # Sort by modification time, newest first
            matches.sort(key=lambda x: x[1], reverse=True)

            if not matches:
                return ToolResult.success(f"No files matching '{pattern}'")

            file_list = "\n".join(m[0] for m in matches)
            return ToolResult.success(
                f"Found {len(matches)} files:\n{file_list}",
                count=len(matches),
            )
        except Exception as e:
            return ToolResult.failure(f"Glob error: {e}")
