"""Unit tests for core tools."""

import os
import tempfile
from pathlib import Path

import pytest

from devagent.tools.base import ToolRegistry
from devagent.tools.file_read import ReadFileTool
from devagent.tools.file_write import WriteFileTool
from devagent.tools.file_edit import EditFileTool
from devagent.tools.glob_search import GlobTool
from devagent.tools.grep_search import GrepTool
from devagent.tools.bash import BashTool


@pytest.fixture
def tmp_project(tmp_path):
    """Create a temporary project directory with sample files."""
    # Create sample files
    (tmp_path / "main.py").write_text("def hello():\n    print('Hello, World!')\n\nhello()\n")
    (tmp_path / "utils.py").write_text("def add(a, b):\n    return a + b\n\ndef multiply(a, b):\n    return a * b\n")
    (tmp_path / "config.json").write_text('{"name": "test", "version": "1.0"}\n')
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "nested.py").write_text("import os\nprint(os.getcwd())\n")
    return tmp_path


class TestReadFileTool:
    @pytest.mark.asyncio
    async def test_read_existing_file(self, tmp_project):
        tool = ReadFileTool(str(tmp_project))
        result = await tool.execute(path="main.py")
        assert not result.is_error
        assert "hello" in result.output
        assert "1\t" in result.output  # Line numbers

    @pytest.mark.asyncio
    async def test_read_with_line_range(self, tmp_project):
        tool = ReadFileTool(str(tmp_project))
        result = await tool.execute(path="utils.py", start_line=1, end_line=2)
        assert not result.is_error
        assert "add" in result.output
        assert "multiply" not in result.output

    @pytest.mark.asyncio
    async def test_read_nonexistent_file(self, tmp_project):
        tool = ReadFileTool(str(tmp_project))
        result = await tool.execute(path="nonexistent.py")
        assert result.is_error

    @pytest.mark.asyncio
    async def test_directory_traversal_blocked(self, tmp_project):
        tool = ReadFileTool(str(tmp_project))
        result = await tool.execute(path="../../../etc/passwd")
        assert result.is_error
        assert "Access denied" in result.error


class TestWriteFileTool:
    @pytest.mark.asyncio
    async def test_write_new_file(self, tmp_project):
        tool = WriteFileTool(str(tmp_project))
        result = await tool.execute(path="new_file.py", content="print('new')\n")
        assert not result.is_error
        assert (tmp_project / "new_file.py").read_text() == "print('new')\n"

    @pytest.mark.asyncio
    async def test_write_creates_directories(self, tmp_project):
        tool = WriteFileTool(str(tmp_project))
        result = await tool.execute(path="deep/nested/dir/file.py", content="x = 1\n")
        assert not result.is_error
        assert (tmp_project / "deep/nested/dir/file.py").exists()


class TestEditFileTool:
    @pytest.mark.asyncio
    async def test_search_and_replace(self, tmp_project):
        tool = EditFileTool(str(tmp_project))
        result = await tool.execute(
            path="main.py",
            edits=[{"search": "Hello, World!", "replace": "Hi, Universe!"}],
        )
        assert not result.is_error
        content = (tmp_project / "main.py").read_text()
        assert "Hi, Universe!" in content

    @pytest.mark.asyncio
    async def test_edit_not_found(self, tmp_project):
        tool = EditFileTool(str(tmp_project))
        result = await tool.execute(
            path="main.py",
            edits=[{"search": "NONEXISTENT_STRING", "replace": "replacement"}],
        )
        assert result.is_error


class TestGlobTool:
    @pytest.mark.asyncio
    async def test_find_python_files(self, tmp_project):
        tool = GlobTool(str(tmp_project))
        result = await tool.execute(pattern="**/*.py")
        assert not result.is_error
        assert "main.py" in result.output
        assert "nested.py" in result.output

    @pytest.mark.asyncio
    async def test_find_json_files(self, tmp_project):
        tool = GlobTool(str(tmp_project))
        result = await tool.execute(pattern="*.json")
        assert not result.is_error
        assert "config.json" in result.output


class TestGrepTool:
    @pytest.mark.asyncio
    async def test_search_for_function(self, tmp_project):
        tool = GrepTool(str(tmp_project))
        result = await tool.execute(pattern="def add")
        assert not result.is_error
        assert "utils.py" in result.output

    @pytest.mark.asyncio
    async def test_search_with_regex(self, tmp_project):
        tool = GrepTool(str(tmp_project))
        result = await tool.execute(pattern=r"def \w+\(a, b\)")
        assert not result.is_error
        assert "add" in result.output
        assert "multiply" in result.output


class TestBashTool:
    @pytest.mark.asyncio
    async def test_simple_command(self, tmp_project):
        tool = BashTool(str(tmp_project))
        result = await tool.execute(command="echo 'hello'")
        assert not result.is_error
        assert "hello" in result.output

    @pytest.mark.asyncio
    async def test_blocked_command(self, tmp_project):
        tool = BashTool(str(tmp_project))
        result = await tool.execute(command="rm -rf /")
        assert result.is_error
        assert "BLOCKED" in result.output or "BLOCKED" in (result.error or "")

    @pytest.mark.asyncio
    async def test_timeout(self, tmp_project):
        tool = BashTool(str(tmp_project))
        result = await tool.execute(command="sleep 10", timeout=1)
        assert result.is_error
        assert "timed out" in (result.error or "")

    def test_needs_confirmation(self, tmp_project):
        tool = BashTool(str(tmp_project))
        assert tool.needs_confirmation("rm -rf build/")
        assert tool.needs_confirmation("git push --force")
        assert not tool.needs_confirmation("echo hello")
        assert not tool.needs_confirmation("python main.py")


class TestToolRegistry:
    def test_register_and_get(self, tmp_project):
        registry = ToolRegistry()
        tool = ReadFileTool(str(tmp_project))
        registry.register(tool)
        assert registry.get("ReadFile") is tool
        assert len(registry) == 1

    def test_get_schemas(self, tmp_project):
        registry = ToolRegistry()
        registry.register(ReadFileTool(str(tmp_project)))
        registry.register(GrepTool(str(tmp_project)))
        schemas = registry.get_schemas()
        assert len(schemas) == 2
        names = [s["name"] for s in schemas]
        assert "ReadFile" in names
        assert "Grep" in names

    @pytest.mark.asyncio
    async def test_execute_unknown_tool(self):
        registry = ToolRegistry()
        result = await registry.execute("UnknownTool", {})
        assert result.is_error
