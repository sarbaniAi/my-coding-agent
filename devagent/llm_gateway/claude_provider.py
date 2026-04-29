"""Claude API provider — default LLM for the agent."""

from __future__ import annotations

import anthropic

from devagent.llm_gateway.base import LLMProvider, LLMResponse, ToolCall


class ClaudeProvider(LLMProvider):
    """Anthropic Claude provider.

    Default model for the enterprise coding agent.
    Supports tool use, streaming, and extended thinking.
    """

    def __init__(
        self,
        api_key: str,
        model: str = "claude-sonnet-4-20250514",
        base_url: str | None = None,
    ):
        self._model = model
        self._client = anthropic.AsyncAnthropic(
            api_key=api_key,
            base_url=base_url,
        )

    @property
    def model_name(self) -> str:
        return self._model

    async def chat(
        self,
        messages: list[dict],
        system: str | None = None,
        tools: list[dict] | None = None,
        temperature: float = 0,
        max_tokens: int = 8192,
    ) -> LLMResponse:
        params: dict = {
            "model": self._model,
            "max_tokens": max_tokens,
            "messages": messages,
            "temperature": temperature,
        }
        if system:
            params["system"] = system
        if tools:
            params["tools"] = self._format_tools(tools)

        response = await self._client.messages.create(**params)
        return self._parse_response(response)

    async def stream_chat(
        self,
        messages: list[dict],
        system: str | None = None,
        tools: list[dict] | None = None,
        temperature: float = 0,
        max_tokens: int = 8192,
    ):
        params: dict = {
            "model": self._model,
            "max_tokens": max_tokens,
            "messages": messages,
            "temperature": temperature,
        }
        if system:
            params["system"] = system
        if tools:
            params["tools"] = self._format_tools(tools)

        async with self._client.messages.stream(**params) as stream:
            async for event in stream:
                if event.type == "content_block_delta":
                    if hasattr(event.delta, "text"):
                        yield LLMResponse(content=event.delta.text, model=self._model)

    def _format_tools(self, tools: list[dict]) -> list[dict]:
        """Convert generic tool schemas to Anthropic format."""
        formatted = []
        for tool in tools:
            formatted.append({
                "name": tool["name"],
                "description": tool["description"],
                "input_schema": tool.get("input_schema", tool.get("parameters", {})),
            })
        return formatted

    def _parse_response(self, response) -> LLMResponse:
        """Parse Anthropic API response into standardized LLMResponse."""
        content_text = ""
        tool_calls = []

        for block in response.content:
            if block.type == "text":
                content_text += block.text
            elif block.type == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=block.id,
                        name=block.name,
                        parameters=block.input,
                    )
                )

        return LLMResponse(
            content=content_text,
            tool_calls=tool_calls,
            usage={
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
            },
            model=self._model,
            stop_reason=response.stop_reason,
        )
