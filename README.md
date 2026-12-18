# Notes Agent

A command-line notes assistant built on the Claude API, written as a learning project.
The agent loop is written by hand (no framework) so every step is visible.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
ant auth login          # or: cp .env.example .env and add your API key
python agent.py
```
