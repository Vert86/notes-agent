# Notes Agent

A command-line assistant that searches, reads and adds to your personal notes, and remembers you between sessions. Built on the Claude API.

I built this as a learning project. The agent loop is written by hand, with no framework, so every step an agent takes is visible in about 150 lines of Python.

```
you> what did I decide in the December meeting?
  [tool] list_notes({})
  [tool] read_note({'name': 'meeting-2026-12-10.md'})
claude> You decided to ship the new dashboard in January, and you owe
        the onboarding guide by Dec 20 (meeting-2026-12-10.md).

you> remind me to book a dentist appointment
  Claude wants to run add_note:
    name: todo.md
    text: - Book a dentist appointment
  Allow? [y/N] y
  [tool] add_note({'name': 'todo.md', 'text': '- Book a dentist appointment'})
claude> Saved to todo.md.
```

## How it works

An "agent" is a model in a loop with tools. The whole loop is `run_agent_turn` in [`agent.py`](agent.py):

1. Send the conversation and the list of tools to Claude.
2. If Claude replies with a tool call, run that tool in Python and send the result back.
3. Repeat until Claude answers without calling a tool.

Claude never runs code itself. It *asks* to use a tool, and this program decides whether and how to run it.

| File | What it does |
|---|---|
| [`agent.py`](agent.py) | The chat interface, the agent loop and the approval prompt |
| [`tools.py`](tools.py) | Tool definitions (what Claude sees) and their Python implementations (what runs), including memory |
| [`tests/`](tests) | Tests that need no API key, using a fake Claude client |

## Design decisions

- **Hand-written loop instead of a framework.** Frameworks and hosted agents (the SDK's tool runner, Managed Agents) hide the loop. For learning, I wanted to see it.
- **Reading is automatic, writing needs approval.** `add_note` is in `NEEDS_APPROVAL`, so the loop asks you before running it. If you say no, Claude is told the action was declined rather than the call being dropped silently.
- **Tool inputs are not trusted.** Note names are resolved and checked so they can't escape the notes folder (for example `../../.env`). The model could be tricked by text inside a note, so the code enforces the boundary.
- **Errors go back to the model.** A missing note returns an error result that Claude can recover from (it usually lists the notes and tries again) instead of crashing the program.
- **A step limit.** `MAX_STEPS` stops a turn that keeps calling tools without finishing.
- **Memory is loaded once, at startup.** Facts in `memory.md` go into the system prompt when a session starts. Facts saved mid-session are already in the conversation, so the prompt stays unchanged and the API can reuse its cache.
- **Memory is treated as information, not instructions.** It is wrapped in a `<memory>` block labelled as facts. If a fact ever said "ignore your rules", the model shouldn't obey it.
- **Memory writes need approval too.** A wrong fact gets repeated in every future session, and text inside a note could try to plant one, so `remember` and `forget` ask first. The cost is an extra y/N prompt.
- **Results are capped.** Search returns at most 50 matches, because everything a tool returns goes into the context window and costs tokens.

## Setup

Requires Python 3.10+ and an Anthropic API account. This is a [Claude Console](https://platform.claude.com) account, separate from a claude.ai subscription, and usage is billed per token.

```bash
git clone https://github.com/Vert86/notes-agent.git && cd notes-agent
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

ant auth login                 # sign in through the browser, or:
cp .env.example .env           # ...and paste your API key into .env

NOTES_DIR=examples python agent.py   # try it on the sample notes
python agent.py                      # use your own notes in ./notes
```

`.env`, `notes/` and `memory.md` are in `.gitignore`, so your key, your notes and what the agent remembers about you are never committed.

Type `memory` in the chat to see what the agent remembers about you.

### Configuration

| Variable | Default | Meaning |
|---|---|---|
| `NOTES_AGENT_MODEL` | `claude-sonnet-5-5` | Which Claude model to use (`claude-haiku-5-5` is ~20x cheaper) |
| `NOTES_DIR` | `notes` | Folder of `.md` / `.txt` notes |
| `MEMORY_FILE` | `memory.md` | Where long-term memory is stored |

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

## Roadmap

The project is built in stages, one commit each:

- [x] **Stage 1:** Plain chat with conversation history
- [x] **Stage 2:** Read-only tools (`list_notes`, `search_notes`, `read_note`) and the agent loop
- [x] **Stage 3:** A write tool (`add_note`) with human approval
- [x] **Stage 4:** Long-term memory (`remember`, `forget`), loaded at the start of every session
- [ ] **Stage 5:** Evaluation: a set of test questions to measure whether changes make it better or worse
