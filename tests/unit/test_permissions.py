"""Unit tests for the permission system."""

import pytest

from devagent.security.permissions import PermissionManager, PermissionMode


class TestPermissionManager:
    def test_ask_mode_denies_everything(self):
        pm = PermissionManager(mode=PermissionMode.ASK)
        assert not pm.is_auto_approved("ReadFile")
        assert not pm.is_auto_approved("Bash")
        assert not pm.is_auto_approved("GitHub")

    def test_read_only_approves_reads(self):
        pm = PermissionManager(mode=PermissionMode.READ_ONLY)
        assert pm.is_auto_approved("ReadFile")
        assert pm.is_auto_approved("Glob")
        assert pm.is_auto_approved("Grep")
        assert not pm.is_auto_approved("WriteFile")
        assert not pm.is_auto_approved("Bash")

    def test_local_mode(self):
        pm = PermissionManager(mode=PermissionMode.LOCAL)
        assert pm.is_auto_approved("ReadFile")
        assert pm.is_auto_approved("WriteFile")
        assert pm.is_auto_approved("Bash")
        assert not pm.is_auto_approved("GitHub")
        assert not pm.is_auto_approved("AzureDevOps")

    def test_autonomous_approves_all(self):
        pm = PermissionManager(mode=PermissionMode.AUTONOMOUS)
        assert pm.is_auto_approved("ReadFile")
        assert pm.is_auto_approved("Bash")
        assert pm.is_auto_approved("GitHub")
        assert pm.is_auto_approved("AzureDevOps")

    def test_explicit_allow_list(self):
        pm = PermissionManager(
            mode=PermissionMode.ASK,
            allow_list=["GitHub"],
        )
        assert pm.is_auto_approved("GitHub")
        assert not pm.is_auto_approved("Bash")

    def test_explicit_deny_list(self):
        pm = PermissionManager(
            mode=PermissionMode.AUTONOMOUS,
            deny_list=["Bash"],
        )
        assert not pm.is_auto_approved("Bash")
        assert pm.is_auto_approved("ReadFile")

    def test_deny_overrides_allow(self):
        pm = PermissionManager(
            mode=PermissionMode.AUTONOMOUS,
            allow_list=["Bash"],
            deny_list=["Bash"],
        )
        assert not pm.is_auto_approved("Bash")

    def test_bash_dangerous_commands_need_confirmation(self):
        pm = PermissionManager(mode=PermissionMode.LOCAL)
        # Normal bash is auto-approved in local mode
        assert pm.is_auto_approved("Bash", {"command": "echo hello"})
        # Dangerous bash commands need confirmation
        assert not pm.is_auto_approved("Bash", {"command": "rm -rf build/"})
        assert not pm.is_auto_approved("Bash", {"command": "git push --force"})
