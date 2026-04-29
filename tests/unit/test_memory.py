"""Unit tests for the memory system."""

import pytest

from devagent.memory.store import MemoryStore


@pytest.fixture
def memory_store(tmp_path):
    return MemoryStore(str(tmp_path), user_id="test-user")


class TestMemoryStore:
    def test_save_and_retrieve(self, memory_store):
        memory_store.save(
            name="user_role",
            content="User is a senior backend engineer.",
            mem_type="user",
            description="User's role and expertise",
        )
        result = memory_store.get_relevant("")
        assert "senior backend engineer" in result

    def test_save_multiple_types(self, memory_store):
        memory_store.save("role", "Backend engineer", "user", "Role info")
        memory_store.save("no-mocks", "Don't mock the DB", "feedback", "Testing preference")
        memory_store.save("migration", "DB migration in progress", "project", "Current project")

        all_memories = memory_store.get_relevant("")
        assert "Backend engineer" in all_memories
        assert "Don't mock" in all_memories
        assert "migration" in all_memories

    def test_filter_by_type(self, memory_store):
        memory_store.save("role", "Engineer", "user", "Role")
        memory_store.save("feedback1", "Be concise", "feedback", "Style pref")

        user_only = memory_store.get_relevant("", mem_type="user")
        assert "Engineer" in user_only
        assert "concise" not in user_only

    def test_list_memories(self, memory_store):
        memory_store.save("m1", "Content 1", "user", "First memory")
        memory_store.save("m2", "Content 2", "feedback", "Second memory")

        entries = memory_store.list_memories()
        assert len(entries) == 2
        names = {e.name for e in entries}
        assert "m1" in names
        assert "m2" in names

    def test_delete_memory(self, memory_store):
        memory_store.save("to_delete", "Remove me", "user", "Temporary")
        assert memory_store.delete("to_delete")
        entries = memory_store.list_memories()
        assert len(entries) == 0

    def test_invalid_type_raises(self, memory_store):
        with pytest.raises(ValueError):
            memory_store.save("bad", "Content", "invalid_type", "Bad type")

    def test_index_file_updated(self, memory_store):
        memory_store.save("test", "Content", "user", "A test memory")
        index = (memory_store._base / "MEMORY.md").read_text()
        assert "user_test.md" in index
