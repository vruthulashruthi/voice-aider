"""
voice/transcribe.py
Loads Whisper small model once at startup.
Preprocesses audio (normalize, noise gate, resample) then transcribes.
Logs raw and cleaned transcriptions to transcription.log.
"""

import os
import re
import logging
import numpy as np
import soundfile as sf

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------
_log_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "transcription.log")
logging.basicConfig(
    filename=_log_path,
    level=logging.DEBUG,
    format="%(asctime)s  %(levelname)s  %(message)s",
)
_logger = logging.getLogger("transcribe")

# ---------------------------------------------------------------------------
# Module-level Whisper model (loaded once)
# ---------------------------------------------------------------------------
_whisper_model = None
TARGET_SR = 16000
NOISE_GATE_THRESHOLD = 0.01

FILLER_WORDS_RE = re.compile(
    r"^\s*(um+|uh+|er+|hmm+|ah+|like|so|well|you know)[,.\s]+",
    re.IGNORECASE,
)


def load_model() -> None:
    """Import whisper and load the 'small' model. Call once at startup."""
    global _whisper_model
    if _whisper_model is None:
        import whisper  # imported here so the rest of the module loads without it
        print("⏳ Loading Whisper small model (first run downloads ~460 MB)…")
        _whisper_model = whisper.load_model("small")
        print("✅ Whisper model loaded.")


def preprocess_audio(audio: np.ndarray, sr: int) -> np.ndarray | None:
    """
    1. Resample to TARGET_SR if needed (via scipy).
    2. Convert to mono if stereo.
    3. Normalize to [-1, 1].
    4. Apply noise gate — return None if below threshold.
    """
    # Mono
    if audio.ndim > 1:
        audio = audio.mean(axis=1)

    # Resample
    if sr != TARGET_SR:
        try:
            from scipy.signal import resample_poly
            from math import gcd
            g = gcd(TARGET_SR, sr)
            audio = resample_poly(audio, TARGET_SR // g, sr // g).astype(np.float32)
        except Exception as e:
            _logger.warning(f"Resample failed: {e}. Proceeding without resampling.")

    # Normalize
    peak = np.max(np.abs(audio))
    if peak > 0:
        audio = audio / peak

    # Noise gate
    mean_amp = float(np.mean(np.abs(audio)))
    if mean_amp < NOISE_GATE_THRESHOLD:
        _logger.info(f"Noise gate triggered (mean_amp={mean_amp:.4f}). Discarding.")
        return None

    return audio.astype(np.float32)


def _clean_transcription(raw: str) -> str:
    """Strip fillers, whitespace, capitalize."""
    text = raw.strip()
    # Remove leading fillers repeatedly
    for _ in range(5):
        cleaned = FILLER_WORDS_RE.sub("", text).strip()
        if cleaned == text:
            break
        text = cleaned
    # Capitalize first letter
    if text:
        text = text[0].upper() + text[1:]
    return text


def transcribe(wav_path: str) -> str | None:
    """
    Read the WAV file, preprocess, run Whisper.
    Returns cleaned transcription, or None if too short / noisy.
    """
    if _whisper_model is None:
        raise RuntimeError("Whisper model not loaded. Call load_model() first.")

    # Load audio
    audio, sr = sf.read(wav_path, dtype="float32")

    processed = preprocess_audio(audio, sr)
    if processed is None:
        _logger.info("Audio discarded by noise gate.")
        return None

    # Transcribe
    result = _whisper_model.transcribe(processed, language="en", fp16=False)
    raw_text: str = result.get("text", "").strip()
    _logger.info(f"RAW transcription: {raw_text!r}")

    cleaned = _clean_transcription(raw_text)
    _logger.info(f"CLEANED transcription: {cleaned!r}")

    word_count = len(cleaned.split())
    if word_count < 3:
        _logger.info(f"Too short ({word_count} words). Discarding.")
        return None

    return cleaned
