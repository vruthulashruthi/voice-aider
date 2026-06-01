"""
cleaner.py
Best-effort cleanup for files written into ./workspace.
"""

from __future__ import annotations

import logging
from pathlib import Path


_logger = logging.getLogger("cleaner")
_log_path = Path(__file__).resolve().parent / "clean.log"

if not _logger.handlers:
    handler = logging.FileHandler(_log_path)
    handler.setFormatter(logging.Formatter("%(asctime)s  %(levelname)s  %(message)s"))
    _logger.addHandler(handler)
    _logger.setLevel(logging.INFO)


_COMMENT_PREFIXES = {
    ".py": ("#",),
    ".js": ("//",),
    ".ts": ("//",),
    ".tsx": ("//",),
    ".jsx": ("//",),
    ".css": ("/*",),
    ".html": ("<!--",),
    ".md": ("<!--",),
    ".sql": ("--",),
}


def _looks_like_prose(line: str) -> bool:
    lowered = line.strip().lower()
    if not lowered:
        return False
    if len(lowered.split()) < 4:
        return False
    indicators = ("=", "(", ")", "{", "}", ";", "import ", "def ", "class ", "function ")
    return not any(token in lowered for token in indicators)


def _clean_text(text: str, suffix: str) -> tuple[str, list[str]]:
    removed: list[str] = []
    prefixes = _COMMENT_PREFIXES.get(suffix, ())
    cleaned_lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            cleaned_lines.append(line)
            continue
        if any(stripped.startswith(prefix) for prefix in prefixes):
            removed.append(line)
            continue
        if _looks_like_prose(line):
            removed.append(line)
            continue
        cleaned_lines.append(line)

    cleaned = "\n".join(cleaned_lines).strip() + ("\n" if cleaned_lines else "")
    return cleaned, removed


def clean_workspace(workspace_dir: str) -> None:
    """Clean every file under the workspace directory in place."""
    root = Path(workspace_dir)
    if not root.exists():
        return

    for path in root.rglob("*"):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue

        cleaned, removed = _clean_text(text, path.suffix.lower())
        if removed and cleaned != text:
            try:
                path.write_text(cleaned, encoding="utf-8")
                for line in removed:
                    _logger.info("Removed from %s: %s", path, line)
            except Exception as exc:
                _logger.warning("Failed to clean %s: %s", path, exc)