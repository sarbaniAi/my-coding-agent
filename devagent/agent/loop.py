"""The core agentic loop — think, act, observe, repeat."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import structlog

from devagent.agent.context import ConversationManager
from devagent.agent.events import AgentEvent, EventType
from devagent.agent.system_prompt import build_system_prompt
from devagent.llm_gateway.base import LLMProvider, ToolCall
from devagent.memory.store import MemoryStore
from devagent.security.permissions import PermissionManager
from devagent.skills.engine import SkillEngine
from devagent.tools.base import ToolRegistry

logger = structlog.get_logger()

# Maximum iterations to prevent infinite loops
MAX_ITERATIONS = 50


class AgentLoop:
    """The core agent loop.

    Flow:
    1. User sends a message
    2. Build context (system prompt + memories + conversation history)
    3. Send to LLM with available tools
    4. If LLM returns text → stream to user
    5. If LLM returns tool calls → check permissions → execute → feed results back
    6. Repeat until LLM stops calling tools (or max iterations)
    """

    def __init__(
        self,
        llm: LLMProvider,
        tools: ToolRegistry,
        memory: MemoryStore,
        permissions: PermissionManager,
        skills: SkillEngine | None = None,
        working_dir: str = ".",
        user_name: str = "",
        project_name: str = "",
        custom_instructions: str = "",
    ):
        self.llm = llm
        self.tools = tools
        self.memory = memory
        self.permissions = permissions
        self.skills = skills
        self.working_dir = working_dir
        self.conversation = ConversationManager()
        self._user_name = user_name
        self._project_name = project_name
        self._custom_instructions = custom_instructions

        # Build and set system prompt
        memories = self.memory.get_relevant("")
        system = build_system_prompt(
            working_dir=working_dir,
            user_name=user_name,
            project_name=project_name,
            memories=memories,
            custom_instructions=custom_instructions,
        )
        self.conversation.set_system_prompt(system)

    async def run(self, user_message: str) -> AsyncIterator[AgentEvent]:
        """Process a user message through the agent loop.

        Yields AgentEvent objects that the UI should render.
        For permission requests, the UI must call event.approve() or event.deny()
        before the loop continues.
        """
        # Check if a skill should handle this
        if self.skills:
            skill = self.skills.match(user_message)
            if skill:
                expanded = self.skills.expand(skill, {"user_message": user_message})
                user_message = expanded

        # Add user message to conversation
        self.conversation.add_user_message(user_message)

        iteration = 0
        while iteration < MAX_ITERATIONS:
            iteration += 1

            yield AgentEvent(type=EventType.STATUS, data="Thinking...")

            # Call LLM
            try:
                response = await self.llm.chat(
                    messages=self.conversation.get_messages(),
                    system=self.conversation.system_prompt,
                    tools=self.tools.get_schemas(),
                )
            except Exception as e:
                yield AgentEvent(type=EventType.ERROR, data=f"LLM error: {e}")
                return

            logger.info(
                "llm_response",
                model=response.model,
                has_text=bool(response.content),
                tool_calls=len(response.tool_calls),
                usage=response.usage,
            )

            # Emit text content
            if response.content:
                yield AgentEvent(type=EventType.TEXT, data=response.content)

            # No tool calls → done
            if not response.tool_calls:
                # Add assistant response to conversation
                self.conversation.add_assistant_message(response.content)
                yield AgentEvent(type=EventType.DONE)
                return

            # Process tool calls
            # Build the full assistant content (text + tool_use blocks)
            assistant_content = []
            if response.content:
                assistant_content.append({"type": "text", "text": response.content})

            for tool_call in response.tool_calls:
                assistant_content.append({
                    "type": "tool_use",
                    "id": tool_call.id,
                    "name": tool_call.name,
                    "input": tool_call.parameters,
                })

            self.conversation.add_assistant_message(assistant_content)

            # Execute each tool call
            for tool_call in response.tool_calls:
                yield AgentEvent(
                    type=EventType.TOOL_CALL,
                    data={"name": tool_call.name, "params": tool_call.parameters},
                )

                # Permission check
                if not self.permissions.is_auto_approved(tool_call.name, tool_call.parameters):
                    perm_event = AgentEvent(
                        type=EventType.PERMISSION_REQUEST,
                        data=tool_call,
                    )
                    yield perm_event

                    # Wait for user response (the UI must set this)
                    wait_count = 0
                    while perm_event.is_approved is None and wait_count < 300:
                        await asyncio.sleep(0.1)
                        wait_count += 1

                    if not perm_event.is_approved:
                        self.conversation.add_tool_result(
                            tool_call.id,
                            "Tool call denied by user.",
                        )
                        yield AgentEvent(
                            type=EventType.TOOL_RESULT,
                            data={"name": tool_call.name, "denied": True},
                        )
                        continue

                # Execute the tool
                result = await self.tools.execute(tool_call.name, tool_call.parameters)

                # Truncate very large outputs to avoid blowing up context
                output = result.output
                if len(output) > 50_000:
                    output = output[:50_000] + "\n\n[Output truncated at 50,000 characters]"

                self.conversation.add_tool_result(tool_call.id, output)

                yield AgentEvent(
                    type=EventType.TOOL_RESULT,
                    data={
                        "name": tool_call.name,
                        "output": output[:500],  # Preview for UI
                        "is_error": result.is_error,
                    },
                )

        # Hit max iterations
        yield AgentEvent(
            type=EventType.ERROR,
            data=f"Agent stopped after {MAX_ITERATIONS} iterations (safety limit).",
        )

    def reset(self) -> None:
        """Reset conversation state for a new session."""
        self.conversation.clear()
        memories = self.memory.get_relevant("")
        system = build_system_prompt(
            working_dir=self.working_dir,
            user_name=self._user_name,
            project_name=self._project_name,
            memories=memories,
            custom_instructions=self._custom_instructions,
        )
        self.conversation.set_system_prompt(system)
