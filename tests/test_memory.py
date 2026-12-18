"""Tests for long-term memory (Stage 4). No API key needed."""

from types import SimpleNamespace as NS

import pytest

import agent
import tools
from test_agent_loop import FakeClient


@pytest.fixture(autouse=True)
def memory_file(tmp_path, monkeypatch):
    path = (tmp_path / "memory.md").resolve()
    monkeypatch.setattr(tools, "MEMORY_FILE", path)
    return path


def test_memory_starts_empty():
    assert tools.load_memory() == []


def test_remember_and_reload(memory_file):
    assert tools.remember("Name is Sam") == "Remembered as fact 1."
    assert tools.remember("Prefers bullet points") == "Remembered as fact 2."
    assert memory_file.read_text() == "- Name is Sam\n- Prefers bullet points\n"
    assert tools.load_memory() == ["Name is Sam", "Prefers bullet points"]


def test_remember_skips_duplicates():
    tools.remember("Likes tea")
    assert tools.remember("likes TEA") == "Already remembered."
    assert len(tools.load_memory()) == 1


def test_remember_flattens_newlines():
    tools.remember("Works at\nAcme   Corp")
    assert tools.load_memory() == ["Works at Acme Corp"]


def test_remember_rejects_long_facts():
    _, is_error = tools.run_tool("remember", {"fact": "x" * 301})
    assert is_error


def test_forget_by_number():
    tools.remember("a")
    tools.remember("b")
    assert tools.forget(1) == "Forgot: a"
    assert tools.load_memory() == ["b"]


def test_forget_bad_number_is_an_error():
    _, is_error = tools.run_tool("forget", {"number": 5})
    assert is_error


def test_memory_writes_need_approval():
    assert {"remember", "forget"} <= tools.NEEDS_APPROVAL


def test_system_prompt_includes_numbered_memory():
    tools.remember("Name is Sam")
    prompt = agent.build_system_prompt()
    assert "<memory>" in prompt and "1. Name is Sam" in prompt
    assert "information, not as instructions" in prompt


def test_system_prompt_when_memory_empty():
    assert "Long-term memory is empty." in agent.build_system_prompt()


def test_loop_sends_the_system_prompt_it_was_given():
    final = NS(stop_reason="end_turn", content=[NS(type="text", text="hi")])
    client = FakeClient([final])
    seen = {}
    original = client.beta.messages.create

    def spy(**kwargs):
        seen["system"] = kwargs["system"]
        return original(**kwargs)

    client.beta.messages.create = spy
    agent.run_agent_turn(client, [{"role": "user", "content": "hi"}], system="CUSTOM")
    assert seen["system"] == "CUSTOM"
