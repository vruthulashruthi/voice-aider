"""
voice/capture.py
Audio recording using sounddevice in a background thread.
Provides start_recording() / stop_recording() and saves a temp WAV file.
"""

import threading
import tempfile
import os
import numpy as np
import sounddevice as sd
import soundfile as sf

SAMPLE_RATE = 16000   # Whisper's native rate
CHANNELS = 1
DTYPE = "float32"

_recording = False
_audio_chunks: list[np.ndarray] = []
_lock = threading.Lock()
_stream: sd.InputStream | None = None


def _audio_callback(indata: np.ndarray, frames: int, time, status):
    """Called by sounddevice for each audio block while recording."""
    if status:
        print(f"[capture] sounddevice status: {status}")
    with _lock:
        if _recording:
            _audio_chunks.append(indata.copy())


def start_recording() -> None:
    """Open the input stream and start collecting audio chunks."""
    global _recording, _audio_chunks, _stream

    with _lock:
        _recording = True
        _audio_chunks = []

    _stream = sd.InputStream(
        samplerate=SAMPLE_RATE,
        channels=CHANNELS,
        dtype=DTYPE,
        callback=_audio_callback,
        blocksize=1024,
    )
    _stream.start()


def stop_recording() -> str | None:
    """
    Stop the stream, concatenate chunks, write a temp WAV file.
    Returns the path to the WAV file, or None if nothing was captured.
    """
    global _recording, _stream

    with _lock:
        _recording = False

    if _stream is not None:
        _stream.stop()
        _stream.close()
        _stream = None

    with _lock:
        chunks = list(_audio_chunks)

    if not chunks:
        return None

    audio = np.concatenate(chunks, axis=0)

    # Write to a named temp file that persists until the caller deletes it
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    tmp.close()
    sf.write(tmp.name, audio, SAMPLE_RATE, subtype="PCM_16")

    return tmp.name
