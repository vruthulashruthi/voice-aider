# Voice-Aider — Design Report

## Why Aider?

Aider was chosen as the target agent because:
- It has a clean, well-documented CLI that is straightforward to wrap with `subprocess`.
- It supports a persistent session over stdin/stdout, which means we can send multiple
  commands without restarting the process.
- It integrates natively with OpenAI-compatible APIs (including Groq) via its `--model`
  flag with zero custom code.
- It manages its own git integration, file tracking, and diff display — features we get
  for free.
- It is pip-installable and has no system-level dependencies beyond Python.

---

## Why Local Whisper Over Cloud STT?

| Concern | Cloud STT | Local Whisper |
|---------|-----------|---------------|
| Cost | Per-minute billing | Free |
| Privacy | Audio sent to third party | Stays on device |
| Rate limits | Yes (per provider) | None |
| Latency | Network round-trip | Local CPU/GPU |
| Offline use | ✗ | ✓ |

Whisper `small` achieves word-error rates competitive with commercial APIs for
clear English speech and runs in 2–5 s on a modern CPU — fast enough for a
push-to-talk workflow where the user expects a short pause after releasing SPACE.

---

## Why Groq?

- **Free tier** with generous daily token limits, sufficient for development and demos.
- **OpenAI-compatible API** — Aider supports it out of the box with `--model groq/<model>`.
- **Fast inference** — Groq's LPU hardware delivers low latency responses.
- No credit card required to start.

---

## Push-to-Talk Design: Hold vs. Tap

A **hold-to-talk** model was chosen over tap-to-toggle for three reasons:

1. **Natural termination** — releasing the key is an unambiguous signal that the
   utterance is complete. Tap-to-toggle requires the user to remember to tap again,
   leading to runaway recordings.
2. **Accidental trigger prevention** — a brief accidental tap does not start a recording
   that gets sent to Aider. The user must consciously hold the key.
3. **Physical affordance** — the SPACEBAR is the largest key on any keyboard, easy to
   find without looking, and universally available.

Debouncing is implemented by tracking a `_is_recording` flag under a `threading.Lock`.
Repeated `on_press` events (which OS key-repeat generates) are ignored while the flag
is True.

---

## File Resolution and Auto-Add

When a transcription contains edit-intent keywords (`edit`, `modify`, `fix`, etc.),
`file_resolver.py` does the following:

1. Scans the transcription for explicit filenames (`main.py`, `index.html`) using a
   regex that matches `word.ext` patterns.
2. Falls back to extension-from-word mapping (e.g. "the python file" → `.py`) if no
   explicit filename is found.
3. Searches `./workspace/` recursively with `os.walk`.
4. If exactly one match: sends `/add <path>` to Aider before the edit instruction so
   Aider has the file in its context.
5. If multiple matches: lists them and prompts the user to say the number.
6. If no match: informs the user without blocking.

This avoids the friction of manually typing `/add` commands while still being explicit
about which file is in scope.

---

## Code Cleaner

`cleaner.py` post-processes every file Aider writes to `./workspace/`:

- Detects language by extension.
- Strips comment lines using per-language regexes (e.g. `#` for Python, `//` for JS,
  `--` for SQL).
- Strips "prose lines" — lines that have no code syntax indicators
  (`=`, `(`, `)`, `{`, `}`, `import`, `def`, etc.) and look like English sentences.
- Strips leading/trailing blank lines.
- Writes the cleaned content back in place.
- Logs every removed line to `clean.log`.

**Why this is useful:** LLMs often add explanatory comments, file headers, or markdown-
style prose into generated code files. For submission artefacts or embedded deployment
files, having comment-free, tightly-scoped code is preferable.

**Safety:** Lines that match `CODE_INDICATORS` are never removed even if they look
like comments (e.g. a URL stored in a string). The `--no-clean` flag disables cleaning
entirely for cases where comments are desired.

---

## Rate Limit Mitigation Strategy

Groq's free tier enforces per-minute and per-day token limits.  Voice-Aider mitigates
this at three levels:

1. **`--no-stream`** — disabling streaming means Aider sends one complete request
   rather than opening a streaming connection, reducing per-request overhead.
2. **Minimum send interval** — a 3-second lock between consecutive sends prevents
   burst traffic from rapid successive voice commands.
3. **Exponential backoff on 429** — if Groq returns a rate-limit error, the bridge
   waits 10 s → 20 s → 40 s before retrying, up to 3 retries, then returns to the
   listening state without crashing.

---

## Alternatives Evaluated and Rejected

| Alternative | Reason Rejected |
|-------------|----------------|
| Google Cloud STT | Paid after free tier; privacy concern |
| OpenAI Whisper API | Costs money; adds network dependency |
| `vosk` (offline STT) | Lower accuracy than Whisper small |
| OpenAI GPT-4o via API | Costs money; Groq free tier sufficient |
| `tap-to-toggle` for recording | Ambiguous termination; risk of sending partial speech |
| File watching via `watchdog` | Overkill; polling workspace post-send is simpler |
| Wake word via `snowboy` | Unmaintained; Python 3.10+ incompatible |
| `pyaudio` for recording | Less Pythonic API than `sounddevice` |

## Other commercial agents and APIs considered

We also evaluated a few popular commercial/editor-integrated assistants and third-party LLM providers:

- **VS Code Copilot** — excellent for in-editor, inline code suggestions and deeply integrated into the development workflow. Copilot is geared toward editor usage rather than a terminal CLI agent, and its UX model (IDE-focused completions) made it awkward to wrap as a persistent stdin/stdout agent. It also requires a paid subscription for long-term use; for a demo of a standalone terminal agent, Copilot offered limited benefit compared with a server-backed LLM.

- **Anthropic Claude** — a high-quality conversational model with strong safety controls. Claude's API is a viable alternative to Groq or OpenAI for natural-language code generation, but it is a paid service with usage-based billing and rate limits. For a free-tier demo and low-cost development, Groq's free tier was a better fit; for production-grade privacy or safety constraints, Claude would be a strong candidate and should be evaluated under expected request volume.

- **Groq API (usage and trade-offs)** — Groq was selected because it offers an OpenAI-compatible endpoint with a free tier sufficient for demos. However, Groq enforces per-minute and per-day token quotas; these limits drove several design choices (repo-map size, minimum send interval, and exponential backoff). The `REPORT.md` and `README.md` document these limits and provide guidance on lowering token usage (smaller repo-map, smaller model, or local fallback). If you expect heavy usage, evaluate Groq pricing and quota increases or consider a different provider with a larger free tier or predictable billing.

---

## Limitations and Trade-offs

- **Latency:** Whisper `small` on CPU adds 2–5 s of transcription delay per voice
  command.  Acceptable for a coding workflow but noticeable for rapid back-and-forth.
- **Groq daily quota:** Heavy sessions (large files, many edits) can exhaust the free
  tier's 500 K tokens/day limit.
- **Aider subprocess coupling:** The system relies on Aider's stdin/stdout interface.
  Changes to Aider's CLI in future versions may break the bridge.
- **cleaner.py heuristics:** The prose-detection heuristic is intentionally conservative
  to avoid removing valid code, but may miss some LLM-generated boilerplate prose.
- **Wake word reliability:** The experimental wake-word detector runs Whisper `tiny`
  on every 2-second window, which is CPU-intensive and prone to false positives.

---

## How Hands-Free Is It in Practice?

With the SPACEBAR approach: **95% hands-free**.  The user needs one hand to hold the
SPACEBAR.  For true hands-free operation, enable the experimental wake-word listener
(`wake_word.py`), which removes even that requirement at the cost of occasional false
triggers.

The terminal output (Aider's responses, file diffs, status messages) is entirely
visual — no TTS output is provided per the assignment spec.
