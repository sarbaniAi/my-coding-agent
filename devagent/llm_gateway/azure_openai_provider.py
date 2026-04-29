"""Azure OpenAI provider — for data residency and fallback."""

from __future__ import annotations

import json

from openai import AsyncAzureOpenAI

from devagent.llm_gateway.base import LLMProvider, LLMResponse, ToolCall


class AzureOpenAIProvider(LLMProvider):
    """Azure OpenAI provider.

    Use for:
    - Data residency requirements (data stays in Azure region)
    - Fallback when Claude API is unavailable
    - Organizations that mandate Azure-only services
    """

    def __init__(
        self,
        endpoint: str,
        api_key: str,
        deployment: str,
        api_version: str = "2024-12-01-preview",
    ):
        self._deployment = deployment
        self._client = AsyncAzureOpenAI(
            azure_endpoint=endpoint,
            api_key=api_key,
            api_version=api_version,
        )

    @property
    def model_name(self) -> str:
        return f"azure/{self._deployment}"

    async def chat(
        self,
        messages: list[dict],
        system: str | None = None,
        tools: list[dict] | None = None,
        temperature: float = 0,
        max_tokens: int = 8192,
    ) -> LLMResponse:
        oai_messages = self._convert_messages(messages, system)
        params: dict = {
            "model": self._deployment,
            "messages": oai_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            params["tools"] = self._format_tools(tools)

        response = await self._client.chat.completions.create(**params)
        return self._parse_response(response)

    async def stream_chat(
        self,
        messages: list[dict],
        system: str | None = None,
        tools: list[dict] | None = None,
        temperature: float = 0,
        max_tokens: int = 8192,
    ):
        oai_messages = self._convert_messages(messages, system)
        params: dict = {
            "model": self._deployment,
            "messages": oai_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if tools:
            params["tools"] = self._format_tools(tools)

        stream = await self._client.chat.completions.create(**params)
        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield LLMResponse(
                    content=chunk.choices[0].delta.content,
                    model=self._deployment,
                )

    def _convert_messages(self, messages: list[dict], system: str | None) -> list[dict]:
        """Convert from Anthropic-style messages to OpenAI format."""
        oai_messages = []
        if system:
            oai_messages.append({"role": "system", "content": system})

        for msg in messages:
            if isinstance(msg.get("content"), str):
                oai_messages.append(msg)
            elif isinstance(msg.get("content"), list):
                # Handle Anthropic-style content blocks
                text_parts = []
                for block in msg["content"]:
                    if isinstance(block, dict) and block.get("type") == "text":
                        text_parts.append(block["text"])
                    elif isinstance(block, dict) and block.get("type") == "tool_result":
                        oai_messages.append({
                            "role": "tool",
                            "tool_call_id": block.get("tool_use_id", ""),
                            "content": block.get("content", ""),
                        })
                        continue
                if text_parts:
                    oai_messages.append({"role": msg["role"], "content": "\n".join(text_parts)})

        return oai_messages

    def _format_tools(self, tools: list[dict]) -> list[dict]:
        """Convert generic tool schemas to OpenAI function calling format."""
        return [
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool["description"],
                    "parameters": tool.get("input_schema", tool.get("parameters", {})),
                },
            }
            for tool in tools
        ]

    def _parse_response(self, response) -> LLMResponse:
        choice = response.choices[0]
        tool_calls = []

        if choice.message.tool_calls:
            for tc in choice.message.tool_calls:
                tool_calls.append(
                    ToolCall(
                        id=tc.id,
                        name=tc.function.name,
                        parameters=json.loads(tc.function.arguments),
                        type="function",
                    )
                )

        return LLMResponse(
            content=choice.message.content or "",
            tool_calls=tool_calls,
            usage={
                "input_tokens": response.usage.prompt_tokens,
                "output_tokens": response.usage.completion_tokens,
            },
            model=self._deployment,
            stop_reason=choice.finish_reason,
        )
