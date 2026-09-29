# Versioned system prompts for the assistant (CLAUDE.md section 9, step
# 2). A prompt is never edited once it has been used: a change is a new
# file (v2.md) and a new CURRENT, so every answer can be traced to the
# exact instructions it was given (each answer records its version).
from functools import cache
from pathlib import Path

CURRENT = "v1"

_DIR = Path(__file__).resolve().parent


@cache
def system_prompt(version: str = CURRENT) -> str:
    """The prompt text for a version. Cached, the files never change
    while the server runs."""
    return (_DIR / f"{version}.md").read_text(encoding="utf-8")
