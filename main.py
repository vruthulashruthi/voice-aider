"""
main.py
Entry point for the Voice-Aider system.
Hold SPACE to record, release to transcribe and send to Aider.
Press Q or Ctrl+C to quit.

Usage:
    python main.py           # normal mode
    python main.py --no-clean  # skip code cleaning after Aider writes files
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time

# ---------------------------------------------------------------------------
# Resolve project root so sibling imports work regardless of cwd
# ---------------------------------------------------------------------------
_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _ROOT)

import aider_bridge
import file_resolver
import cleaner
from commands import parser as command_parser
from commands import handlers as command_handlers
from voice import capture, transcribe, keyboard_listener

WORKSPACE_DIR = os.path.join(_ROOT, "workspace")

# ---------------------------------------------------------------------------
# CLI args
# ---------------------------------------------------------------------------
_parser = argparse.ArgumentParser(description="Voice interface for Aider")
_parser.add_argument(
    "--no-clean",
    action="store_true",
    help="Skip automatic code cleaning after Aider writes files",
)
_args = _parser.parse_args()

# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------
_is_recording = False
_quit_event = threading.Event()
_listener_ref = None


# ---------------------------------------------------------------------------
# Voice pipeline callbacks
# ---------------------------------------------------------------------------
def _on_space_press() -> None:
    global _is_recording
    _is_recording = True
    print("\n🎤 RECORDING… (release SPACE to send)", flush=True)
    capture.start_recording()


def _on_space_release() -> None:
    global _is_recording
    _is_recording = False
    print("⏳ Transcribing…", flush=True)

    wav_path = capture.stop_recording()
    if wav_path is None:
        print("⚠️  No audio captured. Try again.", flush=True)
        return

    try:
        text = transcribe.transcribe(wav_path)
    finally:
        try:
            os.unlink(wav_path)
        except OSError:
            pass

    if text is None:
        print("⚠️  Too short or unclear. Hold SPACE and speak again.", flush=True)
        return

    print(f"📨 Sending to Aider: {text}", flush=True)

    parsed = command_parser.parse_transcription(text)
    if parsed.kind == "empty":
        print("⚠️  Empty transcription. Ignoring.", flush=True)
        return

    if parsed.kind == "system":
        ctx = command_handlers.CommandContext(
            restart_agent=lambda: aider_bridge.launch_aider(),
            stop_recording=_cancel_recording,
            request_exit=_request_exit,
            print_line=lambda line: print(line, flush=True),
        )
        result = command_handlers.execute_system_command(parsed.command or "", ctx)
        if result == "exit":
            return
        return

    # File creation (spoken "create ...")
    if file_resolver.create_requested(text):
        created = file_resolver.create_file(text)
        if created:
            print(f"📁 Created file: {created}", flush=True)
            aider_bridge.add_file_to_aider(created)
        else:
            # Fall back to resolution for edit-like commands
            pass

    # Local edit fallback: if Aider fails to apply edits, do a simple local edit
    if file_resolver.edit_requested(text):
        print("🔧 Edit requested — attempting local edit...", flush=True)
        try:
            edited = file_resolver.edit_file(text)
        except Exception as e:
            edited = None
            print(f"❌ Local edit failed with exception: {e}", flush=True)
        if edited:
            print(f"✏️  Locally edited file: {edited}", flush=True)
            aider_bridge.add_file_to_aider(edited)
        else:
            print("ℹ️  Local edit made no changes; relying on Aider to apply edits.", flush=True)

    # File resolution for edit-like commands
    if file_resolver.needs_file_resolution(text):
        matches = file_resolver.resolve(text)
        if matches:
            if len(matches) == 1:
                print(f"📎 Auto-adding file: {matches[0]}", flush=True)
                aider_bridge.add_file_to_aider(matches[0])
            else:
                print("🔍 Multiple files found:", flush=True)
                for i, p in enumerate(matches, 1):
                    print(f"   {i}. {p}", flush=True)
                print("🎤 Say the number to choose a file.", flush=True)
                # We still send the original instruction; user can disambiguate
        else:
            print("📂 File not found in workspace.", flush=True)

    success = aider_bridge.send_to_aider(text)
    if not success:
        print("❌ Failed to send to Aider. Returning to listening state.", flush=True)
        return

    # Post-process workspace files if cleaning is enabled
    if not _args.no_clean:
        _run_cleaner_async()


def _run_cleaner_async() -> None:
    """Run the workspace cleaner in a background thread."""
    def _clean():
        time.sleep(3)   # Give Aider time to finish writing files
        cleaner.clean_workspace(WORKSPACE_DIR)
    threading.Thread(target=_clean, daemon=True).start()


def _cancel_recording() -> None:
    """Best-effort stop for an active recording."""
    global _is_recording
    if _is_recording:
        _is_recording = False
        try:
            wav_path = capture.stop_recording()
            if wav_path:
                try:
                    os.unlink(wav_path)
                except OSError:
                    pass
        except Exception as exc:
            print(f"⚠️  Failed to stop recording cleanly: {exc}", flush=True)


def _request_exit() -> None:
    """Signal the app to exit and stop the listener."""
    _quit_event.set()
    keyboard_listener.stop_listener()


# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------
def main() -> None:
    print("=" * 60)
    print("  🎙  Voice-Aider  —  AI coding via voice")
    print("=" * 60)

    # 1. Create workspace
    os.makedirs(WORKSPACE_DIR, exist_ok=True)
    print(f"📁 Workspace: {os.path.abspath(WORKSPACE_DIR)}")

    # 2. Load Whisper
    transcribe.load_model()

    # 3. Launch Aider
    aider_bridge.launch_aider()

    # 4. Start keyboard listener
    global _listener_ref
    listener = keyboard_listener.start_listener(
        on_press=_on_space_press,
        on_release=_on_space_release,
    )
    _listener_ref = listener

    # 5. Print usage
    print()
    print("┌─────────────────────────────────────────┐")
    print("│  HOLD SPACE  → record voice command      │")
    print("│  RELEASE     → transcribe & send         │")
    print("│  Q / Ctrl+C  → quit                      │")
    if _args.no_clean:
        print("│  [--no-clean mode: file cleaning off]   │")
    print("└─────────────────────────────────────────┘")
    print()

    # Main loop: wait until listener stops (Q pressed) or Ctrl+C
    try:
        listener.join()
    except KeyboardInterrupt:
        pass
    finally:
        print("\n🛑 Shutting down…")
        keyboard_listener.stop_listener()
        aider_bridge.shutdown_aider()
        print("✅ Goodbye!")


if __name__ == "__main__":
    main()
