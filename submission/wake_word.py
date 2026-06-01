"""
wake_word.py  [EXPERIMENTAL / OPTIONAL]
Continuously listens for the phrase "hey aider" using energy-based VAD
and keyword spotting via Whisper.  When detected, triggers a recording
cycle automatically — no SPACEBAR needed.

⚠️  This module is experimental.  It may trigger false positives in noisy
environments.  The primary push-to-talk interface in main.py is more reliable.

To enable, import and call start_wake_word_listener() before the main loop.
It runs entirely in a daemon thread and does not block.
"""

from __future__ import annotations

import threading
import time
import numpy as np

try:
    import sounddevice as sd
    _SD_AVAILABLE = True
except ImportError:
    _SD_AVAILABLE = False

SAMPLE_RATE = 16000
WINDOW_SECONDS = 2          # seconds of audio to check at a time
ENERGY_THRESHOLD = 0.02     # minimum energy to attempt Whisper decode
WAKE_PHRASE = "hey aider"
CHECK_INTERVAL = 0.5        # seconds between wake checks

_running = False
_on_wake_cb = None
_thread: threading.Thread | None = None


def _capture_window() -> np.ndarray | None:
    """Record WINDOW_SECONDS of audio and return numpy array."""
    if not _SD_AVAILABLE:
        return None
    try:
        audio = sd.rec(
            int(WINDOW_SECONDS * SAMPLE_RATE),
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
        )
        sd.wait()
        return audio.flatten()
    except Exception:
        return None


def _check_for_wake_word(audio: np.ndarray) -> bool:
    """Return True if the wake phrase is detected in the audio."""
    energy = float(np.mean(np.abs(audio)))
    if energy < ENERGY_THRESHOLD:
        return False   # silence / noise gate

    try:
        import whisper
        import tempfile, soundfile as sf

        # Use the tiny model for speed in the wake-word loop
        model = whisper.load_model("tiny")
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            sf.write(tmp.name, audio, SAMPLE_RATE, subtype="PCM_16")
            result = model.transcribe(tmp.name, language="en", fp16=False)
            text: str = result.get("text", "").strip().lower()
            import os; os.unlink(tmp.name)

        return WAKE_PHRASE in text
    except Exception:
        return False


def _listen_loop() -> None:
    global _running
    print("👂 Wake-word listener active (say 'Hey Aider' to start recording)…")
    while _running:
        audio = _capture_window()
        if audio is not None and _check_for_wake_word(audio):
            print("\n🔔 Wake word detected! Starting recording…")
            if _on_wake_cb:
                _on_wake_cb()
        time.sleep(CHECK_INTERVAL)


def start_wake_word_listener(on_wake) -> None:
    """
    Start the background wake-word listener.
    on_wake: callable triggered when "hey aider" is detected.
    """
    global _running, _on_wake_cb, _thread
    if not _SD_AVAILABLE:
        print("⚠️  sounddevice not available — wake-word listener disabled.")
        return
    _on_wake_cb = on_wake
    _running = True
    _thread = threading.Thread(target=_listen_loop, daemon=True)
    _thread.start()


def stop_wake_word_listener() -> None:
    global _running
    _running = False
    if _thread:
        _thread.join(timeout=3)
