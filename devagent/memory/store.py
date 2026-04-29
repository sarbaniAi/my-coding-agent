"""File-based memory store with optional Cosmos DB backend.

Memory types:
- user: Information about the developer (role, preferences, expertise)
- feedback: Guidance on how the agent should behave
- project: Ongoing work, goals, decisions
- reference: Pointers to external resources
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml


VALID_MEMORY_TYPES = {"user", "feedback", "project", "reference"}


class MemoryEntry:
    """A single memory record."""

    def __init__(
        self,
        name: str,
        description: str,
        mem_type: str,
        content: str,
        file_path: Path | None = None,
        created_at: str = "",
    ):
        self.name = name
        self.description = description
        self.mem_type = mem_type
        self.content = content
        self.file_path = file_path
        self.created_at = created_at or datetime.utcnow().isoformat()


class MemoryStore:
    """Persistent memory store.

    Default implementation: file-based (one .md file per memory).
    Each memory has YAML frontmatter with metadata.

    Directory layout:
      .devagent/memory/
        MEMORY.md          # Index file
        user_role.md        # Individual memory files
        feedback_testing.md
        project_migration.md
    """

    def __init__(self, project_dir: str, user_id: str = "default"):
        self._base = Path(project_dir) / ".devagent" / "memory"
        self._base.mkdir(parents=True, exist_ok=True)
        self._index_path = self._base / "MEMORY.md"
        self._user_id = user_id

        if not self._index_path.exists():
            self._index_path.write_text("# Memory Index\n\n")

    def save(
        self,
        name: str,
        content: str,
        mem_type: str,
        description: str,
    ) -> MemoryEntry:
        """Save a memory to disk.

        Args:
            name: Short identifier (e.g., 'user_role', 'feedback_testing')
            content: The memory content
            mem_type: One of: user, feedback, project, reference
            description: One-line description for index search
        """
        if mem_type not in VALID_MEMORY_TYPES:
            raise ValueError(f"Invalid memory type: {mem_type}. Must be one of {VALID_MEMORY_TYPES}")

        # Sanitize filename
        safe_name = re.sub(r"[^a-z0-9_-]", "_", name.lower())
        filename = f"{mem_type}_{safe_name}.md"
        filepath = self._base / filename

        # Build frontmatter + content
        frontmatter = {
            "name": name,
            "description": description,
            "type": mem_type,
            "created_at": datetime.utcnow().isoformat(),
            "user_id": self._user_id,
        }

        file_content = f"---\n{yaml.dump(frontmatter, default_flow_style=False)}---\n\n{content}\n"
        filepath.write_text(file_content)

        # Update index
        self._update_index(filename, description)

        return MemoryEntry(
            name=name,
            description=description,
            mem_type=mem_type,
            content=content,
            file_path=filepath,
        )

    def get_relevant(self, query: str, mem_type: str | None = None) -> str:
        """Load memories, optionally filtered by type.

        For small teams (<100 users), simple file scan is sufficient.
        For larger deployments, add embedding-based retrieval.
        """
        memories = []

        for f in sorted(self._base.glob("*.md")):
            if f.name == "MEMORY.md":
                continue

            text = f.read_text()

            # Filter by type if requested
            if mem_type and f"type: {mem_type}" not in text:
                continue

            # Extract content (skip frontmatter)
            parts = text.split("---", 2)
            if len(parts) >= 3:
                content = parts[2].strip()
                # Get description from frontmatter
                try:
                    meta = yaml.safe_load(parts[1])
                    header = f"[{meta.get('type', '?')}] {meta.get('name', f.stem)}: {meta.get('description', '')}"
                    memories.append(f"{header}\n{content}")
                except yaml.YAMLError:
                    memories.append(content)
            else:
                memories.append(text)

        return "\n---\n".join(memories) if memories else ""

    def list_memories(self) -> list[MemoryEntry]:
        """List all saved memories."""
        entries = []
        for f in sorted(self._base.glob("*.md")):
            if f.name == "MEMORY.md":
                continue
            try:
                text = f.read_text()
                parts = text.split("---", 2)
                if len(parts) >= 3:
                    meta = yaml.safe_load(parts[1])
                    entries.append(MemoryEntry(
                        name=meta.get("name", f.stem),
                        description=meta.get("description", ""),
                        mem_type=meta.get("type", "unknown"),
                        content=parts[2].strip(),
                        file_path=f,
                        created_at=meta.get("created_at", ""),
                    ))
            except Exception:
                continue
        return entries

    def delete(self, name: str) -> bool:
        """Delete a memory by name."""
        for f in self._base.glob("*.md"):
            if name in f.stem:
                f.unlink()
                return True
        return False

    def _update_index(self, filename: str, description: str) -> None:
        """Add or update an entry in the index file."""
        current = self._index_path.read_text()

        # Remove existing entry for this file
        lines = [l for l in current.splitlines() if filename not in l]

        # Add new entry
        lines.append(f"- [{filename}]({filename}): {description}")

        self._index_path.write_text("\n".join(lines) + "\n")
