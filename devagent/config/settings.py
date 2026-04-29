"""Agent configuration — loads from YAML config files and environment.

Config resolution order (later overrides earlier):
1. Built-in defaults
2. System config: /etc/devagent/config.yaml
3. User config: ~/.devagent/config.yaml
4. Project config: .devagent/config.yaml
5. Environment variables (DEVAGENT_*)
6. CLI flags
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class AgentConfig:
    """Complete agent configuration."""

    # LLM settings
    llm_provider: str = "claude"
    llm_model: str = "claude-sonnet-4-20250514"
    llm_fallback_provider: str = ""
    llm_temperature: float = 0
    llm_max_tokens: int = 8192

    # Permission settings
    permission_mode: str = "local"
    allow_list: list[str] = field(default_factory=lambda: ["ReadFile", "Glob", "Grep"])
    deny_list: list[str] = field(default_factory=list)

    # Memory settings
    memory_enabled: bool = True
    memory_backend: str = "file"  # file | cosmos

    # Plugin settings
    plugin_dirs: list[str] = field(default_factory=list)
    skills_dirs: list[str] = field(default_factory=list)

    # Auth settings
    auth_enabled: bool = False
    azure_tenant_id: str = ""
    azure_client_id: str = ""

    # Integration settings
    github_enabled: bool = True
    azuredevops_enabled: bool = False
    azuredevops_org_url: str = ""
    azuredevops_pat: str = ""

    # Data residency
    data_region: str = ""
    force_regional_llm: bool = False

    # Telemetry
    telemetry_enabled: bool = True
    audit_log_dir: str = ".devagent/audit"

    # Working directory
    working_dir: str = "."
    project_name: str = ""


def load_config(
    project_dir: str = ".",
    cli_overrides: dict[str, Any] | None = None,
) -> AgentConfig:
    """Load configuration with full resolution chain."""
    config = AgentConfig()

    # Load from config files
    config_files = [
        Path("/etc/devagent/config.yaml"),
        Path.home() / ".devagent" / "config.yaml",
        Path(project_dir) / ".devagent" / "config.yaml",
    ]

    for config_file in config_files:
        if config_file.exists():
            try:
                data = yaml.safe_load(config_file.read_text()) or {}
                _apply_yaml_config(config, data)
            except Exception:
                pass

    # Apply environment variables
    _apply_env_vars(config)

    # Apply CLI overrides
    if cli_overrides:
        for key, value in cli_overrides.items():
            if hasattr(config, key) and value is not None:
                setattr(config, key, value)

    # Set working dir
    config.working_dir = str(Path(project_dir).resolve())

    return config


def _apply_yaml_config(config: AgentConfig, data: dict) -> None:
    """Apply YAML config dict to AgentConfig."""
    mapping = {
        "model.provider": "llm_provider",
        "model.name": "llm_model",
        "model.fallback": "llm_fallback_provider",
        "model.temperature": "llm_temperature",
        "model.max_tokens": "llm_max_tokens",
        "permissions.mode": "permission_mode",
        "permissions.allow_list": "allow_list",
        "permissions.deny_list": "deny_list",
        "memory.enabled": "memory_enabled",
        "memory.storage": "memory_backend",
        "plugins.dirs": "plugin_dirs",
        "skills.dirs": "skills_dirs",
        "auth.enabled": "auth_enabled",
        "auth.tenant_id": "azure_tenant_id",
        "auth.client_id": "azure_client_id",
        "integrations.github": "github_enabled",
        "integrations.azure_devops.enabled": "azuredevops_enabled",
        "integrations.azure_devops.org_url": "azuredevops_org_url",
        "data_residency.region": "data_region",
        "data_residency.force_regional_llm": "force_regional_llm",
        "telemetry.enabled": "telemetry_enabled",
    }

    def _get_nested(d: dict, path: str) -> Any:
        keys = path.split(".")
        for key in keys:
            if isinstance(d, dict):
                d = d.get(key)
            else:
                return None
        return d

    for yaml_path, attr_name in mapping.items():
        value = _get_nested(data, yaml_path)
        if value is not None and hasattr(config, attr_name):
            setattr(config, attr_name, value)


def _apply_env_vars(config: AgentConfig) -> None:
    """Apply DEVAGENT_* environment variables."""
    env_mapping = {
        "DEVAGENT_PROVIDER": "llm_provider",
        "DEVAGENT_MODEL": "llm_model",
        "DEVAGENT_PERMISSION_MODE": "permission_mode",
        "DEVAGENT_AUTH_ENABLED": "auth_enabled",
        "AZURE_TENANT_ID": "azure_tenant_id",
        "AZURE_CLIENT_ID": "azure_client_id",
        "AZDO_ORG_URL": "azuredevops_org_url",
        "AZDO_PAT": "azuredevops_pat",
        "DEVAGENT_DATA_REGION": "data_region",
    }

    for env_var, attr_name in env_mapping.items():
        value = os.environ.get(env_var)
        if value is not None:
            # Handle bool conversion
            current = getattr(config, attr_name)
            if isinstance(current, bool):
                setattr(config, attr_name, value.lower() in ("true", "1", "yes"))
            else:
                setattr(config, attr_name, value)
