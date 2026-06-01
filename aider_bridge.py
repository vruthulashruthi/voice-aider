"""
aider_bridge.py
Launches Aider as a persistent subprocess and provides send_to_aider() /
add_file_to_aider() helpers with Groq rate-limit retry logic.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import queue
import time

# ---------------------------------------------------------------------------
# Rate-limit retry settings
# ---------------------------------------------------------------------------
RETRY_DELAYS = [10, 20, 40]   # seconds between retries (exponential-ish)
MIN_SEND_INTERVAL = 3.0        # minimum seconds between consecutive sends
RATE_LIMIT_MARKER = "429"      # substring Aider prints when Groq rate-limits

WORKSPACE_DIR = os.path.join(os.path.dirname(__file__), "workspace")

_aider_proc: subprocess.Popen | None = None
_last_send_time: float = 0.0
_send_lock = threading.Lock()

# Reader infrastructure to capture Aider stdout for request/response flows
_output_queue: "queue.Queue[str]" | None = None
_reader_thread: threading.Thread | None = None
_prompt_event = threading.Event()


# ---------------------------------------------------------------------------
# Subprocess launch
# ---------------------------------------------------------------------------
def launch_aider() -> None:
    """Start Aider as a persistent subprocess."""
    global _aider_proc

    api_key = os.environ.get("GROQ_API_KEY", "")
    # Defensive: strip accidental whitespace the user may have added.
    if api_key is not None:
        api_key = api_key.strip()

    if not api_key:
        print("⚠️  GROQ_API_KEY is not set. Aider may fail to connect to Groq.")

    os.makedirs(WORKSPACE_DIR, exist_ok=True)

    cmd = [
        sys.executable, "-m", "aider",
        "--model", "groq/llama-3.3-70b-versatile",
        "--no-stream",
        "--yes",
    ]

    # Allow overriding model and repo-map tokens via environment for low-cost runs
    aider_model = os.environ.get("AIDER_MODEL")
    if aider_model:
        # replace the default model arg
        try:
            i = cmd.index("--model")
            cmd[i + 1] = aider_model
        except Exception:
            pass

    repo_map_tokens = os.environ.get("AIDER_REPO_MAP_TOKENS")
    if repo_map_tokens:
        try:
            repo_map_val = int(repo_map_tokens)
            if repo_map_val > 0:
                # Aider CLI accepts --map-tokens to limit repo-map size
                cmd.extend(["--map-tokens", str(repo_map_val)])
        except Exception:
            pass

    env = os.environ.copy()
    # Aider reads GROQ_API_KEY automatically via its openai-compatible layer.
    # We also set OPENAI_API_KEY as a fallback for some aider versions.
    # Make sure the subprocess environment contains the cleaned key.
    if api_key:
        env["GROQ_API_KEY"] = api_key
        env["OPENAI_API_KEY"] = api_key

    print(f"🚀 Launching Aider (model: groq/llama-3.3-70b-versatile)…")
    _aider_proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env=env,
        cwd=WORKSPACE_DIR,
    )
    # Give Aider a moment to print its banner
    time.sleep(2)
    # start a background reader to capture stdout
    global _output_queue, _reader_thread, _prompt_event
    _output_queue = queue.Queue()
    _prompt_event = threading.Event()

    def _reader_loop():
        assert _aider_proc is not None and _aider_proc.stdout is not None
        while True:
            line = _aider_proc.stdout.readline()
            if line == "":
                break
            # Mirror Aider output to the parent stdout so the user still sees it
            try:
                sys.stdout.write(line)
                sys.stdout.flush()
            except Exception:
                pass
            # Push to the capture queue
            try:
                _output_queue.put(line)
            except Exception:
                pass
            # Detect Aider prompt (a line beginning with '>') as end-of-response
            try:
                if line.strip().startswith(">"):
                    _prompt_event.set()
            except Exception:
                pass

    _reader_thread = threading.Thread(target=_reader_loop, daemon=True)
    _reader_thread.start()


def _write_to_aider(text: str) -> None:
    """Write a line to Aider's stdin. Raises RuntimeError if not running."""
    if _aider_proc is None or _aider_proc.poll() is not None:
        raise RuntimeError("Aider process is not running.")
    _aider_proc.stdin.write(text + "\n")
    _aider_proc.stdin.flush()


# ---------------------------------------------------------------------------
# Rate-limit-aware send
# ---------------------------------------------------------------------------
def _send_with_retry(text: str) -> bool:
    """
    Send text to Aider with rate-limit retry logic.
    Returns True on success, False after all retries exhausted.
    """
    for attempt, delay in enumerate([0] + RETRY_DELAYS):
        if delay:
            print(f"⏳ Rate limited by Groq. Retrying in {delay}s…")
            time.sleep(delay)
        try:
            _write_to_aider(text)
            return True
        except RuntimeError as e:
            print(f"❌ Aider error: {e}")
            return False
        except Exception as e:
            err_str = str(e)
            if RATE_LIMIT_MARKER in err_str or "rate" in err_str.lower():
                if attempt < len(RETRY_DELAYS):
                    continue
                print("❌ All Groq retries exhausted. Returning to listening state.")
                return False
            else:
                print(f"❌ Unexpected error sending to Aider: {e}")
                return False
    return False


def send_to_aider(text: str) -> bool:
    """
    Thread-safe send to Aider's stdin.
    Enforces minimum interval between sends.
    Returns True on success.
    """
    with _send_lock:
        now = time.monotonic()
        wait = MIN_SEND_INTERVAL - (now - _last_send_time)
        if wait > 0:
            time.sleep(wait)

        success = _send_with_retry(text)

        globals()["_last_send_time"] = time.monotonic()
        return success


def send_and_get_response(text: str, timeout: float = 30.0) -> str | None:
    """Send `text` to Aider and capture the response until the next prompt.

    Returns the captured output (as a single string) or None on failure/timeouts.
    """
    if _aider_proc is None:
        raise RuntimeError("Aider process is not running.")
    global _output_queue, _prompt_event
    if _output_queue is None:
        return None

    # Clear any previous queued output
    try:
        while not _output_queue.empty():
            _output_queue.get_nowait()
    except Exception:
        pass

    # Clear prompt event
    try:
        _prompt_event.clear()
    except Exception:
        pass

    # Send the instruction
    if not send_to_aider(text):
        return None

    # Wait for the prompt event indicating Aider finished responding
    finished = _prompt_event.wait(timeout)
    if not finished:
        return None

    # Collect all queued lines
    out_lines: list[str] = []
    try:
        while not _output_queue.empty():
            out_lines.append(_output_queue.get_nowait())
    except Exception:
        pass

    return "".join(out_lines)


def add_file_to_aider(filepath: str) -> bool:
    """Send /add <filepath> to Aider so it can see the file's content."""
    return send_to_aider(f"/add {filepath}")


# ---------------------------------------------------------------------------
# Shutdown
# ---------------------------------------------------------------------------
def shutdown_aider() -> None:
    """Gracefully terminate the Aider subprocess."""
    global _aider_proc
    if _aider_proc and _aider_proc.poll() is None:
        try:
            _aider_proc.stdin.write("/exit\n")
            _aider_proc.stdin.flush()
        except Exception:
            pass
        try:
            _aider_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            _aider_proc.kill()
        _aider_proc = None
        print("👋 Aider shut down.")
