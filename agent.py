"""Notes Agent: a command-line assistant built on the Claude API.

Stage 1: plain chat. No tools yet, just a conversation that remembers
what was said earlier in the session.

Run it with:  python agent.py
"""

import os
import sys

import anthropic
from dotenv import load_dotenv

load_dotenv()  # reads ANTHROPIC_API_KEY (and optional settings) from .env

MODEL = os.getenv("NOTES_AGENT_MODEL", "claude-opus-5-5")

SYSTEM_PROMPT = """You are a helpful personal assistant who helps the user \
think through ideas and keep notes. Be concise: answer in a few sentences \
unless the user asks for more detail."""


def ask_claude(client: anthropic.Anthropic, messages: list) -> anthropic.types.beta.BetaMessage:
    """Send the whole conversation to Claude and return its reply.

    The API is stateless: it remembers nothing between calls, so we send
    the full history every time. That list of messages IS the agent's
    short-term memory.
    """
    return client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        messages=messages,
        # Effort controls how hard the model thinks. "medium" is plenty for chat.
        output_config={"effort": "medium"},
        # If the model declines a request, the API retries on a fallback
        # model inside the same call instead of just stopping.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )


def reply_text(response) -> str:
    """Pull the readable text out of a response.

    A response is a list of content blocks (text, thinking, tool calls...).
    We only print the text ones.
    """
    return "\n".join(block.text for block in response.content if block.type == "text")


def main() -> None:
    client = anthropic.Anthropic()  # finds your key in the environment
    messages: list = []

    print(f"Notes Agent ({MODEL}). Type 'quit' to exit.\n")
    while True:
        try:
            user_input = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if user_input.lower() in {"quit", "exit"}:
            break
        if not user_input:
            continue

        messages.append({"role": "user", "content": user_input})

        try:
            response = ask_claude(client, messages)
        except anthropic.AuthenticationError:
            sys.exit("No valid API key. Put one in .env or run: ant auth login")
        except anthropic.RateLimitError:
            print("(rate limited, wait a moment and try again)\n")
            messages.pop()
            continue
        except anthropic.APIConnectionError:
            print("(network error, check your connection)\n")
            messages.pop()
            continue
        except anthropic.APIStatusError as e:
            print(f"(API error {e.status_code}: {e.message})\n")
            messages.pop()
            continue

        if response.stop_reason == "refusal":
            print("claude> (declined to answer that)\n")
            messages.pop()
            continue

        # Append the FULL content, not just the text: it also holds the
        # model's thinking blocks, which must go back unchanged next turn.
        messages.append({"role": "assistant", "content": response.content})
        print(f"claude> {reply_text(response)}\n")


if __name__ == "__main__":
    main()
