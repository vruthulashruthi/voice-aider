"""Handlers for system commands detected from voice input."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable
import os
import sys

import aider_bridge


@dataclass
class CommandContext:
    """Callbacks used by system command handlers."""

    restart_agent: Callable[[], None]
    stop_recording: Callable[[], None]
    request_exit: Callable[[], None]
    print_line: Callable[[str], None] = print


HELP_TEXT = "\n".join(
    [
        "Voice commands:",
        "- stop / cancel: stop the current recording if one is active",
        "- exit / quit: close the application safely",
        "- clear / clear terminal / clean screen: clear the terminal",
        "- new session / reset session: restart the Aider session",
        "- help: show this command list",
    ]
)


def clear_terminal() -> None:
    """Clear the terminal on the current platform."""
    os.system("cls" if os.name == "nt" else "clear")


def execute_system_command(command: str, ctx: CommandContext) -> str:
    """Execute a parsed system command.

    Returns one of: 'continue' or 'exit'.
    """
    command = command.strip().lower()

    if command == "help":
        ctx.print_line(HELP_TEXT)
        return "continue"

    if command == "clear":
        clear_terminal()
        return "continue"

    if command == "new_session":
        ctx.print_line("🔄 Restarting Aider session...")
        aider_bridge.shutdown_aider()
        ctx.restart_agent()
        return "continue"

    if command == "stop":
        ctx.print_line("⏹ Stop requested.")
        ctx.stop_recording()
        return "continue"

    if command == "exit":
        ctx.print_line("👋 Exiting...")
        try:
            aider_bridge.shutdown_aider()
        finally:
            ctx.request_exit()
        return "exit"

    ctx.print_line(f"⚠️ Unknown system command: {command}")
    return "continue"
