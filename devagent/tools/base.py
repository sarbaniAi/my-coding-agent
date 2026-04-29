"""Base tool interface and registry."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolResult:
    """Result of a tool execution."""

    output: str
    error: str | None = None
    is_error: bool = False
    metadata: dict = field(default_factory=dict)

    @classmethod
    def success(cls, output: str, **metadata: Any) -> ToolResult:
        return cls(output=output, metadata=metadata)

    @classmethod
    def failure(cls, error: str, **metadata: Any) -> ToolResult:
        return cls(output="", error=error, is_error=True, metadata=metadata)


class Tool(ABC):
    """Abstract base class for all agent tools.

    Every tool must define:
    - name: unique identifier used in tool calls
    - description: what the tool does (shown to the LLM)
    - parameters: JSON Schema for the tool's input
    - execute(): the actual implementation
    """

    name: str
    description: str
    parameters: dict

    # Tool classification for permission system
    is_read_only: bool = False
    is_local_only: bool = True
    requires_confirmation: bool = False

    @abstractmethod
    async def execute(self, **params: Any) -> ToolResult:
        """Execute the tool with the given parameters."""

    def get_schema(self) -> dict:
        """Return the tool schema in LLM-compatible format."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.parameters,
        }


class ToolRegistry:
    """Central registry of all available tools.

    Tools are registered at startup and can be queried by the agent core
    for schema generation and execution routing.
    """

    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """Register a tool. Overwrites if name already exists."""
        self._tools[tool.name] = tool

    def unregister(self, name: str) -> None:
        """Remove a tool from the registry."""
        self._tools.pop(name, None)

    def get(self, name: str) -> Tool | None:
        """Get a tool by name."""
        return self._tools.get(name)

    def get_schemas(self) -> list[dict]:
        """Return all tool schemas for LLM function calling."""
        return [tool.get_schema() for tool in self._tools.values()]

    async def execute(self, name: str, params: dict) -> ToolResult:
        """Execute a tool by name with the given parameters."""
        tool = self._tools.get(name)
        if not tool:
            return ToolResult.failure(f"Unknown tool: {name}")
        try:
            return await tool.execute(**params)
        except Exception as e:
            return ToolResult.failure(f"Tool '{name}' failed: {e}")

    def list_tools(self) -> list[str]:
        """Return all registered tool names."""
        return list(self._tools.keys())

    def __len__(self) -> int:
        return len(self._tools)
