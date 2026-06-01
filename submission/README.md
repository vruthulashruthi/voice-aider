# Voice-Aider 🎙

A push-to-talk voice interface that wraps **Aider** — the AI coding agent — so
you can interact with it entirely by speaking. Whisper transcribes your voice
locally; Groq provides the LLM backend for free.

---

## System Dependencies

Install these before running `pip install`:

### macOS
```bash
brew install portaudio ffmpeg
```

### Linux (Debian/Ubuntu)
```bash
sudo apt update && sudo apt install -y portaudio19-dev ffmpeg
```

### Windows
- Download and install **FFmpeg** from https://ffmpeg.org/download.html and add it to `PATH`.
- `portaudio` installs automatically via `pip` on Windows in most cases.
- **Known limitation on Windows:** `pynput` keyboard hooks may require running the
  terminal as Administrator.

---

## Installation

```bash
git clone https://github.com/yourname/voice-aider.git
cd voice-aider
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

On the first run, Whisper will automatically download the `small` model (~460 MB).

---

## Groq API Key

1. Visit https://console.groq.com and create a free account.
2. Generate an API key.
3. Export it in your shell:

```bash
export GROQ_API_KEY=your_key_here
```

Add that line to `~/.bashrc` or `~/.zshrc` to make it permanent.

---

## Running

```bash
python main.py
```

Optional flags:

| Flag | Description |
|------|-------------|
| `--no-clean` | Skip automatic comment/prose removal from generated files |

---

## Keyboard Shortcuts

| Key | Action |
|-----|--------|
| **HOLD SPACE** | Start recording your voice command |
| **RELEASE SPACE** | Stop recording → transcribe → send to Aider |
| **Q** | Quit |
| **Ctrl+C** | Quit |

---

## How It Works

1. **Hold SPACE** — `sounddevice` starts capturing microphone audio in a background thread.
2. **Release SPACE** — audio stops, the temp WAV is handed to Whisper `small` for transcription.
3. Whisper output is cleaned (filler words removed, capitalized).
4. If the command contains edit keywords (`edit`, `fix`, `modify`, …), the filename
   is extracted and auto-added to Aider via `/add`.
5. The cleaned transcription is sent to Aider's stdin.
6. Aider calls Groq's `llama-3.3-70b-versatile` and streams the response to your terminal.
7. Any files Aider creates land in `./workspace/` and are automatically cleaned of
   comments and prose by `cleaner.py`.

---

## Project Structure

```
voice-aider/
├── voice/
│   ├── capture.py          # sounddevice recording
│   ├── transcribe.py       # Whisper + preprocessing
│   └── keyboard_listener.py# pynput SPACE hold/release
├── workspace/              # all agent-created files (gitignored)
├── aider_bridge.py         # Aider subprocess + Groq retry logic
├── file_resolver.py        # filename extraction + workspace search
├── cleaner.py              # comment/prose stripping
├── main.py                 # entry point
├── wake_word.py            # experimental: "Hey Aider" detection
├── README.md
├── REPORT.md
├── requirements.txt
└── transcription.log       # auto-created, raw + cleaned transcripts
```

---

## Groq Free-Tier Limits

As of mid-2025, the Groq free tier provides:

| Model | Requests/min | Tokens/min | Tokens/day |
|-------|-------------|-----------|-----------|
| llama-3.3-70b-versatile | 30 | 6 000 | 500 000 |

**How to monitor usage:** Log in to https://console.groq.com → *Usage* tab.

**How Voice-Aider avoids hitting limits:**
- `--no-stream` flag reduces per-request overhead.
- A **3-second minimum delay** between consecutive sends prevents burst traffic.
- If a 429 is returned, the system waits **10 s → 20 s → 40 s** before retrying
  (max 3 retries), then returns to the listening state without crashing.

---

## Demo Setup (under 5 minutes)

```bash
export GROQ_API_KEY=gsk_...
python main.py
# Hold SPACE, say "Create a Python file that prints Hello World"
# Release SPACE — watch Aider write the file in ./workspace/
```

---

## Wake Word (Experimental)

Say **"Hey Aider"** to trigger recording without pressing SPACE.
Enable by importing `wake_word` in `main.py` and calling
`wake_word.start_wake_word_listener(on_wake=_on_space_press)`.
May produce false positives in noisy environments.

---

## Known Limitations

- **Whisper `small`** takes 2–5 seconds to transcribe on CPU; GPU speeds this up significantly.
- Wake-word detection uses Whisper `tiny` per window and is CPU-intensive.
- On Linux Wayland, `pynput` may need `xdotool` or running under XWayland.
- Groq free tier has token-per-day limits; heavy sessions may exhaust the daily quota.
- `cleaner.py` uses heuristics and may occasionally remove valid single-word lines.
- Windows support is best-effort; PortAudio and pynput admin rights may be needed.
