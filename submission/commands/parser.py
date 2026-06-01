"""Lightweight voice command parser.

This module distinguishes system commands from normal coding prompts using
simple keyword and phrase matching. It avoids heavyweight NLP dependencies
and is designed to be easy to extend.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
import re


CommandKind = Literal["empty", "system", "prompt"]


SYSTEM_COMMAND_REGISTRY: dict[str, tuple[str, ...]] = {
    "exit": ("exit", "quit", "close app", "terminate"),
    "clear": ("clear terminal", "clean screen", "clear"),
    "new_session": ("new session", "reset session"),
    "stop": ("stop", "cancel"),
    "help": ("help",),
}


@dataclass(frozen=True)
class ParsedInput:
    kind: CommandKind
    normalized_text: str
    command: str | None = None
    matched_phrase: str | None = None


def normalize_text(text: str | None) -> str:
    """Normalize voice text for parsing."""
    if not text:
        return ""
    return re.sub(r"\s+", " ", text.strip().lower())


def _matches_phrase(text: str, phrase: str) -> bool:
    escaped = re.escape(phrase)
    return re.search(rf"\b{escaped}\b", text) is not None


def parse_transcription(text: str | None) -> ParsedInput:
    """Classify transcription as empty, system command, or coding prompt."""
    normalized = normalize_text(text)
    if not normalized:
        return ParsedInput(kind="empty", normalized_text="")

    # Prefer longer phrases first so "clear terminal" beats "clear".
    for command_name, phrases in SYSTEM_COMMAND_REGISTRY.items():
        for phrase in sorted(phrases, key=len, reverse=True):
            if _matches_phrase(normalized, phrase):
                return ParsedInput(
                    kind="system",
                    normalized_text=normalized,
                    command=command_name,
                    matched_phrase=phrase,
                )

    return ParsedInput(kind="prompt", normalized_text=normalized)
