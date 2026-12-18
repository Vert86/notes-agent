"""Test the agent loop with a fake Claude, so no API key or money is needed.

The fake returns scripted responses: first a tool call, then a final answer.
This checks that our loop runs the tool and sends the result back correctly.
"""

from types import SimpleNamespace as NS

import agent
import tools


class FakeMessages:
    def __init__(self, scripted):
        self.scripted = list(scripted)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append([dict(m) for m in kwargs["messages"]])
        return self.scripted.pop(0)


class FakeClient:
    def __init__(self, scripted):
        self.beta = NS(messages=FakeMessages(scripted))


def test_loop_runs_tool_then_answers(tmp_path, monkeypatch):
    (tmp_path / "ideas.md").write_text("Bake bread\n")
    monkeypatch.setattr(tools, "NOTES_DIR", tmp_path.resolve())

    tool_call = NS(type="tool_use", id="toolu_1", name="search_notes", input={"query": "bread"})
    first = NS(stop_reason="tool_use", content=[tool_call])
    final = NS(stop_reason="end_turn", content=[NS(type="text", text="It's in ideas.md.")])
    client = FakeClient([first, final])

    messages = [{"role": "user", "content": "Where did I write about bread?"}]
    response = agent.run_agent_turn(client, messages)

    assert agent.reply_text(response) == "It's in ideas.md."
    # History: user, assistant(tool call), user(tool result), assistant(answer)
    assert [m["role"] for m in messages] == ["user", "assistant", "user", "assistant"]
    result_block = messages[2]["content"][0]
    assert result_block["tool_use_id"] == "toolu_1"
    assert result_block["content"] == "ideas.md:1: Bake bread"
    assert result_block["is_error"] is False


def test_loop_gives_up_after_max_steps(monkeypatch):
    tool_call = NS(type="tool_use", id="t", name="list_notes", input={})
    looping = [NS(stop_reason="tool_use", content=[tool_call])] * (agent.MAX_STEPS + 1)
    monkeypatch.setattr(tools, "NOTES_DIR", __import__("pathlib").Path("/tmp/empty-notes-test"))
    try:
        agent.run_agent_turn(FakeClient(looping), [{"role": "user", "content": "hi"}])
    except RuntimeError as e:
        assert "Stopped after" in str(e)
    else:
        raise AssertionError("loop should have stopped")


def _write_scenario(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "NOTES_DIR", tmp_path.resolve())
    call = NS(type="tool_use", id="toolu_w", name="add_note",
              input={"name": "todo.md", "text": "Buy milk"})
    first = NS(stop_reason="tool_use", content=[call])
    final = NS(stop_reason="end_turn", content=[NS(type="text", text="ok")])
    return FakeClient([first, final]), [{"role": "user", "content": "Remember to buy milk"}]


def test_declined_write_does_not_run(tmp_path, monkeypatch):
    client, messages = _write_scenario(tmp_path, monkeypatch)
    agent.run_agent_turn(client, messages, approve=lambda name, args: False)
    assert not (tmp_path / "todo.md").exists()
    result = messages[2]["content"][0]
    assert result["is_error"] and "declined" in result["content"]


def test_approved_write_runs(tmp_path, monkeypatch):
    client, messages = _write_scenario(tmp_path, monkeypatch)
    agent.run_agent_turn(client, messages, approve=lambda name, args: True)
    assert (tmp_path / "todo.md").read_text() == "Buy milk\n"
