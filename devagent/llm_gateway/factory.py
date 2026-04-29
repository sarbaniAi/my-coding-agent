"""LLM Gateway factory — instantiate providers by name."""

from __future__ import annotations

import os
from typing import Any

from devagent.llm_gateway.base import LLMProvider
from devagent.llm_gateway.claude_provider import ClaudeProvider
from devagent.llm_gateway.azure_openai_provider import AzureOpenAIProvider


class LLMGateway:
    """Factory for creating LLM providers.

    Reads configuration from environment variables or explicit kwargs.
    Supports automatic fallback: if primary provider fails, try fallback.
    """

    PROVIDERS: dict[str, type[LLMProvider]] = {
        "claude": ClaudeProvider,
        "azure-openai": AzureOpenAIProvider,
    }

    @classmethod
    def create(cls, provider_name: str = "claude", **kwargs: Any) -> LLMProvider:
        """Create an LLM provider instance.

        Args:
            provider_name: One of 'claude', 'azure-openai'.
            **kwargs: Provider-specific configuration. If not provided,
                      reads from environment variables.

        Returns:
            Configured LLMProvider instance.

        Raises:
            ValueError: If provider_name is unknown.
            EnvironmentError: If required env vars are missing.
        """
        if provider_name not in cls.PROVIDERS:
            raise ValueError(
                f"Unknown provider '{provider_name}'. "
                f"Available: {list(cls.PROVIDERS.keys())}"
            )

        if provider_name == "claude":
            return ClaudeProvider(
                api_key=kwargs.get("api_key", os.environ.get("ANTHROPIC_API_KEY", "")),
                model=kwargs.get("model", os.environ.get("DEVAGENT_MODEL", "claude-sonnet-4-20250514")),
                base_url=kwargs.get("base_url"),
            )
        elif provider_name == "azure-openai":
            return AzureOpenAIProvider(
                endpoint=kwargs.get("endpoint", os.environ.get("AZURE_OPENAI_ENDPOINT", "")),
                api_key=kwargs.get("api_key", os.environ.get("AZURE_OPENAI_API_KEY", "")),
                deployment=kwargs.get("deployment", os.environ.get("AZURE_OPENAI_DEPLOYMENT", "")),
            )

        raise ValueError(f"Provider '{provider_name}' not configured")

    @classmethod
    def register(cls, name: str, provider_cls: type[LLMProvider]) -> None:
        """Register a custom LLM provider."""
        cls.PROVIDERS[name] = provider_cls


class FallbackProvider(LLMProvider):
    """Wraps a primary provider with automatic fallback.

    If the primary provider raises an exception, the fallback is tried.
    """

    def __init__(self, primary: LLMProvider, fallback: LLMProvider):
        self._primary = primary
        self._fallback = fallback

    @property
    def model_name(self) -> str:
        return self._primary.model_name

    async def chat(self, messages, system=None, tools=None, temperature=0, max_tokens=8192):
        try:
            return await self._primary.chat(messages, system, tools, temperature, max_tokens)
        except Exception:
            return await self._fallback.chat(messages, system, tools, temperature, max_tokens)

    async def stream_chat(self, messages, system=None, tools=None, temperature=0, max_tokens=8192):
        try:
            async for chunk in self._primary.stream_chat(
                messages, system, tools, temperature, max_tokens
            ):
                yield chunk
        except Exception:
            async for chunk in self._fallback.stream_chat(
                messages, system, tools, temperature, max_tokens
            ):
                yield chunk
