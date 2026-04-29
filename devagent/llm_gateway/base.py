"""Base LLM provider interface and response model."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    """Represents a tool call requested by the LLM."""

    id: str
    name: str
    parameters: dict
    type: str = "tool_use"


@dataclass
class LLMResponse:
    """Standardized response from any LLM provider."""

    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    model: str = ""
    stop_reason: str = ""


class LLMProvider(ABC):
    """Abstract base class for LLM providers.

    All providers must implement the chat() method with a consistent interface.
    This allows the agent core to be completely model-agnostic.
    """

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Return the model identifier string."""

    @abstractmethod
    async def chat(
        self,
        messages: list[dict],
        system: str | None = None,
        tools: list[dict] | None = None,
        temperature: float = 0,
        max_tokens: int = 8192,
    ) -> LLMResponse:
        """Send a chat completion request to the LLM.

        Args:
            messages: Conversation history in provider-neutral format.
            system: Optional system prompt.
            tools: Optional list of tool schemas.
            temperature: Sampling temperature (0 = deterministic).
            max_tokens: Maximum tokens in response.

        Returns:
            Standardized LLMResponse.
        """

    @abstractmethod
    async def stream_chat(
        self,
        messages: list[dict],
        system: str | None = None,
        tools: list[dict] | None = None,
        temperature: float = 0,
        max_tokens: int = 8192,
    ):
        """Stream a chat completion. Yields partial LLMResponse objects."""
