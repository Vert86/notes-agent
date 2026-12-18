"""The tools the agent can use, and the code that runs them.

Each tool has two halves:
  1. A *definition* (name, description, input schema) that we send to Claude
     so it knows the tool exists and how to call it.
  2. A *Python function* that actually does the work when Claude asks.

Claude never runs anything itself. It only asks; our code decides and runs.
"""

import os
from pathlib import Path

NOTES_DIR = Path(os.getenv("NOTES_DIR", "notes")).resolve()

# Long-term memory: facts about the user that survive between sessions.
# Kept outside the notes folder so search_notes doesn't mix the two.
MEMORY_FILE = Path(os.getenv("MEMORY_FILE", "memory.md")).resolve()


# ---------------------------------------------------------------------------
# Tool definitions: this is what Claude sees.
# Good descriptions matter more than anything else here: they are the only
# way the model knows when and how to use each tool.
# ---------------------------------------------------------------------------

TOOLS = [
    {
        "name": "list_notes",
        "description": "List the names of all notes the user has saved. "
        "Use this to see what exists before reading or searching.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "search_notes",
        "description": "Search all notes for a word or phrase (case-insensitive). "
        "Returns each matching line with the note it came from. "
        "Use short, specific queries; try synonyms if nothing matches.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Text to look for."}
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "read_note",
        "description": "Read the full text of one note by its name "
        "(as returned by list_notes or search_notes).",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Note name, e.g. 'ideas.md'."}
            },
            "required": ["name"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "add_note",
        "description": "Save text to a note. Appends to the note if it already "
        "exists, otherwise creates it. The user is asked to approve every "
        "call before it runs. If they decline, do not retry unless asked.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Note name ending in .md or .txt, e.g. 'ideas.md'. "
                    "Prefer adding to an existing note when one fits.",
                },
                "text": {"type": "string", "description": "The text to save."},
            },
            "required": ["name", "text"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "remember",
        "description": "Save a lasting fact about the user to long-term memory, so "
        "you know it in future sessions (e.g. their name, preferences, ongoing "
        "projects). Use it when the user tells you something about themselves "
        "that will matter later, or asks you to remember it. Not for notes: "
        "use add_note for those. One short fact per call. The user approves each call.",
        "input_schema": {
            "type": "object",
            "properties": {
                "fact": {"type": "string", "description": "One short fact, e.g. 'Prefers bullet points'."}
            },
            "required": ["fact"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "forget",
        "description": "Remove a fact from long-term memory by its number (as shown "
        "in the memory section of your instructions). Use it when a fact is wrong, "
        "out of date, or the user asks you to forget it. The user approves each call.",
        "input_schema": {
            "type": "object",
            "properties": {
                "number": {"type": "integer", "description": "The fact's number, starting at 1."}
            },
            "required": ["number"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]

# Tools that change something. The agent loop asks the user before running these.
# Memory writes are included: a bad fact gets repeated in every future session.
NEEDS_APPROVAL = {"add_note", "remember", "forget"}


# ---------------------------------------------------------------------------
# Tool implementations: this is what actually runs.
# ---------------------------------------------------------------------------

class ToolError(Exception):
    """A problem we report back to Claude so it can try something else."""


def _safe_path(name: str) -> Path:
    """Turn a note name into a path, refusing anything outside NOTES_DIR.

    Never trust tool inputs blindly: the model could be tricked (for
    example by text inside a note) into asking for '../../.env'.
    """
    path = (NOTES_DIR / name).resolve()
    if not path.is_relative_to(NOTES_DIR):
        raise ToolError(f"'{name}' is outside the notes folder.")
    return path


def _note_files() -> list[Path]:
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(p for p in NOTES_DIR.rglob("*") if p.is_file() and p.suffix in {".md", ".txt"})


def list_notes() -> str:
    files = _note_files()
    if not files:
        return "There are no notes yet."
    return "\n".join(str(p.relative_to(NOTES_DIR)) for p in files)


def search_notes(query: str) -> str:
    query = query.strip()
    if not query:
        raise ToolError("The search query is empty.")
    hits = []
    for path in _note_files():
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if query.lower() in line.lower():
                hits.append(f"{path.relative_to(NOTES_DIR)}:{line_no}: {line.strip()}")
    if not hits:
        return f"No notes mention '{query}'."
    # Cap the output: tool results go into the context window, and huge
    # results cost tokens and bury the useful part.
    shown = hits[:50]
    more = f"\n...and {len(hits) - 50} more matches." if len(hits) > 50 else ""
    return "\n".join(shown) + more


def read_note(name: str) -> str:
    path = _safe_path(name)
    if not path.is_file():
        raise ToolError(f"No note named '{name}'. Use list_notes to see what exists.")
    return path.read_text(encoding="utf-8")


def add_note(name: str, text: str) -> str:
    if not name.endswith((".md", ".txt")):
        raise ToolError("Note names must end in .md or .txt.")
    if not text.strip():
        raise ToolError("Refusing to save an empty note.")
    path = _safe_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    existed = path.exists()
    with path.open("a", encoding="utf-8") as f:
        if existed and not path.read_text(encoding="utf-8").endswith("\n"):
            f.write("\n")
        f.write(text.rstrip("\n") + "\n")
    return f"{'Appended to' if existed else 'Created'} {name}."


def load_memory() -> list[str]:
    """Return the saved facts, one per line of the memory file."""
    if not MEMORY_FILE.exists():
        return []
    lines = MEMORY_FILE.read_text(encoding="utf-8").splitlines()
    return [line.removeprefix("- ").strip() for line in lines if line.strip()]


def _save_memory(facts: list[str]) -> None:
    MEMORY_FILE.write_text("".join(f"- {fact}\n" for fact in facts), encoding="utf-8")


def remember(fact: str) -> str:
    fact = " ".join(fact.split())  # one line, tidy spaces
    if not fact:
        raise ToolError("The fact is empty.")
    if len(fact) > 300:
        raise ToolError("Keep facts short (under 300 characters); save details with add_note.")
    facts = load_memory()
    if fact.lower() in (f.lower() for f in facts):
        return "Already remembered."
    facts.append(fact)
    _save_memory(facts)
    return f"Remembered as fact {len(facts)}."


def forget(number: int) -> str:
    facts = load_memory()
    if not 1 <= number <= len(facts):
        raise ToolError(f"There is no fact {number}; memory has {len(facts)} facts.")
    removed = facts.pop(number - 1)
    _save_memory(facts)
    return f"Forgot: {removed}"


# Map tool names to functions so the agent loop can dispatch by name.
HANDLERS = {
    "list_notes": list_notes,
    "search_notes": search_notes,
    "read_note": read_note,
    "add_note": add_note,
    "remember": remember,
    "forget": forget,
}


def run_tool(name: str, tool_input: dict) -> tuple[str, bool]:
    """Run one tool call. Returns (result_text, is_error).

    Errors are returned to Claude rather than crashing the program: the
    model can usually recover (fix a typo, try another note) on its own.
    """
    handler = HANDLERS.get(name)
    if handler is None:
        return f"Unknown tool '{name}'.", True
    try:
        return handler(**tool_input), False
    except ToolError as e:
        return str(e), True
    except Exception as e:  # unexpected bug: report it, don't crash the chat
        return f"Tool failed: {type(e).__name__}: {e}", True
