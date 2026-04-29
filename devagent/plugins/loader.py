"""Plugin loader — discover, validate, and apply plugins.

Plugin directory structure:
    plugins/
      my-plugin/
        plugin.json          # Manifest
        tools/
          my_tool.py         # Custom tools
        skills/
          my_skill.yaml      # Custom skills
        hooks/
          on_commit.sh       # Event hooks

plugin.json schema:
    {
        "name": "my-plugin",
        "version": "1.0.0",
        "description": "What this plugin does",
        "author": "Team Name",
        "tools": [
            {
                "module": "tools.my_tool",
                "class": "MyTool"
            }
        ],
        "skills_dir": "skills",
        "hooks": {
            "pre_commit": "hooks/on_commit.sh",
            "post_tool_call": "hooks/log_tool.sh"
        }
    }
"""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import structlog

from devagent.skills.engine import SkillEngine
from devagent.tools.base import Tool, ToolRegistry

logger = structlog.get_logger()


@dataclass
class PluginManifest:
    """Parsed plugin manifest."""

    name: str
    version: str
    description: str
    author: str = ""
    tools: list[dict] = field(default_factory=list)
    skills_dir: str = ""
    hooks: dict[str, str] = field(default_factory=dict)
    plugin_dir: Path = field(default_factory=lambda: Path("."))


class PluginLoader:
    """Discovers and loads plugins from configured directories.

    Plugin search order:
    1. Project-local: .devagent/plugins/
    2. User-global: ~/.devagent/plugins/
    3. System-wide: /etc/devagent/plugins/ (for managed deployments)
    """

    def __init__(self, plugin_dirs: list[str | Path] | None = None):
        if plugin_dirs:
            self._dirs = [Path(d) for d in plugin_dirs]
        else:
            self._dirs = self._default_dirs()

    def discover(self) -> list[PluginManifest]:
        """Find all plugins across all plugin directories."""
        manifests = []
        for plugin_dir in self._dirs:
            if not plugin_dir.exists():
                continue
            for entry in sorted(plugin_dir.iterdir()):
                if not entry.is_dir():
                    continue
                manifest_path = entry / "plugin.json"
                if manifest_path.exists():
                    try:
                        data = json.loads(manifest_path.read_text())
                        manifest = PluginManifest(
                            name=data["name"],
                            version=data.get("version", "0.0.0"),
                            description=data.get("description", ""),
                            author=data.get("author", ""),
                            tools=data.get("tools", []),
                            skills_dir=data.get("skills_dir", ""),
                            hooks=data.get("hooks", {}),
                            plugin_dir=entry,
                        )
                        manifests.append(manifest)
                        logger.info("plugin_discovered", name=manifest.name, version=manifest.version)
                    except Exception as e:
                        logger.warning("plugin_load_error", path=str(entry), error=str(e))
        return manifests

    def apply(
        self,
        manifests: list[PluginManifest],
        tool_registry: ToolRegistry,
        skill_engine: SkillEngine,
    ) -> dict[str, Any]:
        """Load and register all plugin tools and skills.

        Returns a dict of loaded plugin names → hook configurations.
        """
        hooks: dict[str, Any] = {}

        for manifest in manifests:
            # Load tools
            for tool_def in manifest.tools:
                try:
                    tool = self._load_tool(manifest.plugin_dir, tool_def)
                    if tool:
                        tool_registry.register(tool)
                        logger.info("plugin_tool_loaded", plugin=manifest.name, tool=tool.name)
                except Exception as e:
                    logger.warning(
                        "plugin_tool_error",
                        plugin=manifest.name,
                        tool=tool_def,
                        error=str(e),
                    )

            # Load skills
            if manifest.skills_dir:
                skills_path = manifest.plugin_dir / manifest.skills_dir
                count = skill_engine.load_from_directory(skills_path)
                logger.info("plugin_skills_loaded", plugin=manifest.name, count=count)

            # Collect hooks
            if manifest.hooks:
                hooks[manifest.name] = {
                    event: str(manifest.plugin_dir / path)
                    for event, path in manifest.hooks.items()
                }

        return hooks

    def _load_tool(self, plugin_dir: Path, tool_def: dict) -> Tool | None:
        """Dynamically load a tool class from a plugin module."""
        module_path = tool_def.get("module", "")
        class_name = tool_def.get("class", "")

        if not module_path or not class_name:
            return None

        # Convert module path to file path
        parts = module_path.split(".")
        file_path = plugin_dir / Path(*parts).with_suffix(".py")

        if not file_path.exists():
            logger.warning("plugin_tool_not_found", path=str(file_path))
            return None

        # Dynamic import
        spec = importlib.util.spec_from_file_location(module_path, file_path)
        if not spec or not spec.loader:
            return None

        module = importlib.util.module_from_spec(spec)
        sys.modules[module_path] = module
        spec.loader.exec_module(module)

        tool_cls = getattr(module, class_name, None)
        if tool_cls and issubclass(tool_cls, Tool):
            return tool_cls()

        return None

    @staticmethod
    def _default_dirs() -> list[Path]:
        """Default plugin search directories."""
        home = Path.home()
        return [
            Path(".devagent/plugins"),
            home / ".devagent" / "plugins",
        ]
