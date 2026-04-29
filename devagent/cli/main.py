"""DevAgent CLI — the main entry point.

Usage:
    devagent                    # Start interactive session
    devagent "fix the login bug"  # One-shot mode
    devagent --model azure-openai # Use specific provider
    devagent --permission ask     # Override permission mode
"""

from __future__ import annotations

import asyncio
import os
import sys

import click
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.text import Text

from devagent.agent.events import EventType
from devagent.agent.loop import AgentLoop
from devagent.config.settings import AgentConfig, load_config
from devagent.integrations.azure_devops import AzureDevOpsTool
from devagent.integrations.github import GitHubTool
from devagent.llm_gateway.factory import FallbackProvider, LLMGateway
from devagent.memory.store import MemoryStore
from devagent.plugins.loader import PluginLoader
from devagent.security.audit import AuditLogger
from devagent.security.permissions import PermissionManager, PermissionMode
from devagent.skills.engine import SkillEngine
from devagent.telemetry.tracker import UsageTracker
from devagent.tools.base import ToolRegistry
from devagent.tools.bash import BashTool
from devagent.tools.file_edit import EditFileTool
from devagent.tools.file_read import ReadFileTool
from devagent.tools.file_write import WriteFileTool
from devagent.tools.git_ops import GitOpsTool
from devagent.tools.glob_search import GlobTool
from devagent.tools.grep_search import GrepTool

console = Console()


@click.command()
@click.argument("prompt", required=False, default=None)
@click.option("--model", "-m", default=None, help="LLM provider: claude, azure-openai")
@click.option("--permission", "-p", default=None, help="Permission mode: ask, read-only, local, autonomous")
@click.option("--project", "-d", default=".", help="Project directory")
@click.option("--no-memory", is_flag=True, help="Disable memory system")
@click.option("--version", is_flag=True, help="Show version")
def main(
    prompt: str | None,
    model: str | None,
    permission: str | None,
    project: str,
    no_memory: bool,
    version: bool,
):
    """DevAgent — Enterprise AI Coding Assistant."""
    if version:
        from devagent import __version__
        console.print(f"DevAgent v{__version__}")
        return

    # Load config
    overrides = {}
    if model:
        overrides["llm_provider"] = model
    if permission:
        overrides["permission_mode"] = permission
    if no_memory:
        overrides["memory_enabled"] = False

    config = load_config(project, overrides)

    # Print banner
    _print_banner(config)

    # Run
    if prompt:
        asyncio.run(_one_shot(config, prompt))
    else:
        asyncio.run(_interactive(config))


def _print_banner(config: AgentConfig):
    banner = Text()
    banner.append("DevAgent", style="bold cyan")
    banner.append(f" | Model: {config.llm_provider}/{config.llm_model}", style="dim")
    banner.append(f" | Permission: {config.permission_mode}", style="dim")
    console.print(Panel(banner, border_style="cyan"))
    console.print()


def _build_agent(config: AgentConfig) -> AgentLoop:
    """Wire up all components and return the agent."""

    # LLM Provider
    llm = LLMGateway.create(config.llm_provider)
    if config.llm_fallback_provider:
        fallback = LLMGateway.create(config.llm_fallback_provider)
        llm = FallbackProvider(llm, fallback)

    # Tool registry
    tools = ToolRegistry()
    wd = config.working_dir
    tools.register(ReadFileTool(wd))
    tools.register(WriteFileTool(wd))
    tools.register(EditFileTool(wd))
    tools.register(BashTool(wd))
    tools.register(GlobTool(wd))
    tools.register(GrepTool(wd))
    tools.register(GitOpsTool(wd))

    # Integrations
    if config.github_enabled:
        tools.register(GitHubTool())
    if config.azuredevops_enabled:
        tools.register(AzureDevOpsTool(
            org_url=config.azuredevops_org_url,
            pat=config.azuredevops_pat,
        ))

    # Memory
    memory = MemoryStore(config.working_dir) if config.memory_enabled else MemoryStore("/tmp/devagent-nomem")

    # Skills
    skill_engine = SkillEngine()
    default_skills_dir = os.path.join(os.path.dirname(__file__), "..", "..", "skills")
    skill_engine.load_from_directory(default_skills_dir)
    for sd in config.skills_dirs:
        skill_engine.load_from_directory(sd)

    # Plugins
    plugin_loader = PluginLoader(config.plugin_dirs or None)
    plugins = plugin_loader.discover()
    plugin_loader.apply(plugins, tools, skill_engine)

    # Permissions
    mode = PermissionMode(config.permission_mode)
    permissions = PermissionManager(mode=mode, allow_list=config.allow_list, deny_list=config.deny_list)

    return AgentLoop(
        llm=llm,
        tools=tools,
        memory=memory,
        permissions=permissions,
        skills=skill_engine,
        working_dir=config.working_dir,
        project_name=config.project_name,
    )


async def _one_shot(config: AgentConfig, prompt: str):
    """Run a single prompt and exit."""
    agent = _build_agent(config)
    await _process_turn(agent, prompt)


async def _interactive(config: AgentConfig):
    """Run interactive REPL."""
    agent = _build_agent(config)
    console.print("[dim]Type your request. Commands: /help, /reset, /skills, /memory, exit[/dim]\n")

    while True:
        try:
            user_input = console.input("[bold green]> [/bold green]").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\nGoodbye!")
            break

        if not user_input:
            continue
        if user_input.lower() in ("exit", "quit", "/quit"):
            console.print("Goodbye!")
            break
        if user_input == "/help":
            _print_help()
            continue
        if user_input == "/reset":
            agent.reset()
            console.print("[dim]Conversation reset.[/dim]")
            continue
        if user_input == "/skills":
            skills = agent.skills.list_skills() if agent.skills else []
            for s in skills:
                console.print(f"  /{s.name} — {s.description}")
            if not skills:
                console.print("  No skills loaded.")
            continue
        if user_input == "/memory":
            entries = agent.memory.list_memories()
            for e in entries:
                console.print(f"  [{e.mem_type}] {e.name}: {e.description}")
            if not entries:
                console.print("  No memories saved.")
            continue
        if user_input.startswith("!"):
            # Run shell command directly
            os.system(user_input[1:].strip())
            continue

        await _process_turn(agent, user_input)


async def _process_turn(agent: AgentLoop, message: str):
    """Process one agent turn with streaming output."""
    async for event in agent.run(message):
        if event.type == EventType.TEXT:
            console.print(Markdown(event.data))
        elif event.type == EventType.TOOL_CALL:
            name = event.data["name"]
            console.print(f"  [dim][tool: {name}][/dim]")
        elif event.type == EventType.TOOL_RESULT:
            if event.data.get("is_error"):
                console.print(f"  [red]Error: {event.data.get('output', '')}[/red]")
            else:
                preview = event.data.get("output", "")
                if preview:
                    console.print(f"  [dim]{preview}[/dim]")
        elif event.type == EventType.PERMISSION_REQUEST:
            tool_call = event.data
            console.print(f"\n  [yellow]Permission required:[/yellow] {tool_call.name}")
            console.print(f"  [dim]{json.dumps(tool_call.parameters)[:200]}[/dim]")
            answer = console.input("  Allow? [y/n] ").strip().lower()
            if answer in ("y", "yes"):
                event.approve()
            else:
                event.deny()
        elif event.type == EventType.ERROR:
            console.print(f"[red]Error: {event.data}[/red]")
        elif event.type == EventType.STATUS:
            console.print(f"  [dim]{event.data}[/dim]")
        elif event.type == EventType.DONE:
            console.print()


def _print_help():
    help_text = """
**Commands:**
- `/help`     — Show this help
- `/reset`    — Clear conversation history
- `/skills`   — List available skills
- `/memory`   — List saved memories
- `!command`  — Run a shell command directly
- `exit`      — Quit DevAgent

**Slash commands:** Type `/skill-name` to invoke a skill (e.g., `/review`).
"""
    console.print(Markdown(help_text))


# Need json import for permission display
import json

if __name__ == "__main__":
    main()
