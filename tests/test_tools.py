"""Tests for the tools. These run without an API key: tools are plain Python."""

import pytest

import tools


@pytest.fixture(autouse=True)
def notes_dir(tmp_path, monkeypatch):
    """Point the tools at a temporary notes folder for every test."""
    (tmp_path / "ideas.md").write_text("Learn about agents\nBake bread\n")
    (tmp_path / "todo.txt").write_text("Call the dentist\n")
    monkeypatch.setattr(tools, "NOTES_DIR", tmp_path.resolve())
    monkeypatch.setattr(tools, "MEMORY_FILE", (tmp_path / "memory.md").resolve())
    return tmp_path


def test_list_notes():
    assert tools.list_notes() == "ideas.md\ntodo.txt"


def test_search_is_case_insensitive():
    assert tools.search_notes("AGENTS") == "ideas.md:1: Learn about agents"


def test_search_no_match():
    assert "No notes mention" in tools.search_notes("unicorn")


def test_read_note():
    assert tools.read_note("todo.txt") == "Call the dentist\n"


def test_read_missing_note_is_an_error_for_claude():
    result, is_error = tools.run_tool("read_note", {"name": "nope.md"})
    assert is_error and "No note named" in result


def test_cannot_escape_notes_folder():
    result, is_error = tools.run_tool("read_note", {"name": "../../etc/passwd"})
    assert is_error and "outside the notes folder" in result


def test_unknown_tool():
    result, is_error = tools.run_tool("delete_everything", {})
    assert is_error


def test_add_note_creates_then_appends(notes_dir):
    assert tools.add_note("new.md", "first") == "Created new.md."
    assert tools.add_note("new.md", "second") == "Appended to new.md."
    assert (notes_dir / "new.md").read_text() == "first\nsecond\n"


def test_add_note_rejects_bad_names():
    _, is_error = tools.run_tool("add_note", {"name": "script.py", "text": "x"})
    assert is_error
    _, is_error = tools.run_tool("add_note", {"name": "../escape.md", "text": "x"})
    assert is_error


def test_add_note_needs_approval():
    assert "add_note" in tools.NEEDS_APPROVAL
    assert "read_note" not in tools.NEEDS_APPROVAL
