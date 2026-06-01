"""
file_resolver.py
Heuristics for detecting when a transcription likely references a file and
finding matching files in ./workspace.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional

WORKSPACE_DIR = Path(__file__).resolve().parent / "workspace"

_EDIT_INTENT_RE = re.compile(
    r"\b(edit|fix|modify|update|change|refactor|patch|rename|remove|delete|add)\b",
    re.IGNORECASE,
)
_FILE_TOKEN_RE = re.compile(r"\b([\w.-]+\.[A-Za-z0-9]+)\b")


_PROMPT_LINE_RE = re.compile(r"^\s*>\s*")
_CODE_FENCE_RE = re.compile(r"```(?:python)?\s*\n(.*?)\n```", re.S | re.I)


def _extract_generated_code(response: str) -> str:
    """Extract the most likely source code from an Aider/LLM response."""
    fenced = list(_CODE_FENCE_RE.findall(response))
    if fenced:
        return fenced[-1].strip()

    lines: list[str] = []
    keep = True
    for line in response.splitlines():
        stripped = line.strip()
        if not stripped:
            if lines:
                lines.append("")
            continue
        if _PROMPT_LINE_RE.match(line):
            continue
        if stripped.startswith(("workspace/", "Tokens:", "Commit ", "Applied edit", "You can run", "Added ")):
            continue
        if stripped.startswith(("<<<<<<<", "=======", ">>>>>>>")):
            continue
        lines.append(line)

    return "\n".join(lines).strip()


def _looks_like_valid_python(source: str) -> bool:
    """Cheap syntax check for generated Python code."""
    if not source.strip():
        return False
    try:
        compile(source, "<generated>", "exec")
        return True
    except SyntaxError:
        return False


def _build_create_instruction(filename: str, description: str, request_text: str) -> str:
    """Build a strict generation prompt for Aider."""
    goal = description or request_text.strip()
    return (
        f"Create a new file named {filename} in the workspace.\n"
        f"Write complete, correct, runnable Python code that {goal}.\n"
        "Requirements:\n"
        "- Output only the final file contents.\n"
        "- Do not use diff format, search/replace markers, markdown fences, or explanations.\n"
        "- Do not include placeholder text, incomplete code, or triple-quote wrappers unless the code truly needs them.\n"
        "- The file must be valid Python syntax and runnable as a script.\n"
        "- Include a main() entry point when appropriate.\n"
    )


def needs_file_resolution(text: str) -> bool:
    """Return True when the transcription sounds like it refers to a file."""
    return bool(_EDIT_INTENT_RE.search(text))


def _extract_explicit_filenames(text: str) -> list[str]:
    matches = []
    seen = set()
    for match in _FILE_TOKEN_RE.findall(text):
        normalized = match.strip().strip("'\".,:;!?()[]{}")
        if normalized and normalized not in seen:
            seen.add(normalized)
            matches.append(normalized)
    return matches


def resolve(text: str) -> list[str]:
    """Search the workspace for files mentioned in the transcription."""
    explicit = _extract_explicit_filenames(text)
    if explicit:
        matches: list[str] = []
        for root, _dirs, files in os.walk(WORKSPACE_DIR):
            for file_name in files:
                if file_name in explicit:
                    matches.append(str(Path(root) / file_name))
        return matches

    lowered = text.lower()
    extension_map = {
        "python": ".py",
        "py": ".py",
        "javascript": ".js",
        "js": ".js",
        "typescript": ".ts",
        "ts": ".ts",
        "html": ".html",
        "css": ".css",
        "json": ".json",
        "markdown": ".md",
        "md": ".md",
    }

    extension = None
    for token, suffix in extension_map.items():
        if re.search(rf"\b{re.escape(token)}\b", lowered):
            extension = suffix
            break

    if extension is None:
        return []

    matches = []
    for root, _dirs, files in os.walk(WORKSPACE_DIR):
        for file_name in files:
            if file_name.endswith(extension):
                matches.append(str(Path(root) / file_name))
    return matches


def create_requested(text: str) -> bool:
    """Return True when the transcription requests creating a file."""
    return bool(re.search(r"\b(create|make|new)\b", text, re.IGNORECASE))


def create_file(text: str) -> str | None:
    """Create a file in the workspace based on the transcription.

    Returns the created file path or None if nothing was created.
    This is intentionally conservative: it requires an explicit filename.
    """
    explicit = _extract_explicit_filenames(text)

    # If no explicit filename was spoken, generate one from the description.
    if not explicit:
        def _slugify(s: str) -> str:
            s = re.sub(r"[^0-9a-zA-Z]+", "_", s).strip("_").lower()
            return s or "new_file"

        m = re.search(r"create(?: a| an)?\s+([\w\s-]+?)(?: file| that| which| to|$)", text, re.IGNORECASE)
        if m:
            desc_for_name = m.group(1)
        else:
            desc_for_name = " ".join(text.split()[0:4])

        filename = _slugify(desc_for_name) + ".py"
    else:
        filename = explicit[0]

    target = WORKSPACE_DIR / filename
    # If the file already exists, return it
    if target.exists():
        return str(target)

    # Heuristic content generation based on extension and description
    lowered = text.lower()
    desc = ""
    try:
        parts = re.split(re.escape(filename), text, maxsplit=1)
        desc = parts[1].strip() if len(parts) > 1 else ""
    except Exception:
        desc = ""

    suffix = target.suffix.lower()

    # If no explicit filename was provided or the user gave a descriptive request,
    # delegate to the LLM (Aider) to generate the file contents and create the file.
    # If the user explicitly asks to "create" a file, prefer delegating
    # to the LLM even when they supplied an explicit filename (e.g.
    # "create converter.py"). This avoids writing a bare placeholder.
    delegate_to_llm = (not explicit) or bool(desc) or bool(re.search(r"\bcreate\b", text, re.IGNORECASE))
    if delegate_to_llm and suffix == ".py":
        try:
            import aider_bridge as _aider
        except Exception:
            _aider = None

        if _aider is not None:
            # Try twice: initial strict prompt, then a repair prompt if the first
            # response is malformed or not valid Python.
            response_text: Optional[str] = None
            for attempt in range(2):
                instruction = _build_create_instruction(filename, desc, text)
                if attempt == 1 and response_text:
                    instruction += (
                        "\nYour previous output was invalid or incomplete. "
                        "Rewrite the entire file from scratch as clean valid Python only."
                    )
                try:
                    response_text = _aider.send_and_get_response(instruction, timeout=45.0)
                except Exception:
                    response_text = None

                if not response_text:
                    continue

                code = _extract_generated_code(response_text)
                code = re.sub(r"^<<<<<<<.*$|^=======.*$|^>>>>>>>.*$", "", code, flags=re.M).strip()
                if not code:
                    continue
                if suffix == ".py" and not _looks_like_valid_python(code):
                    continue

                try:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(code.rstrip() + "\n", encoding="utf-8")
                    try:
                        _aider.add_file_to_aider(str(target))
                    except Exception:
                        pass
                    return str(target)
                except Exception:
                    continue

        # Ensure the workspace path exists so the caller can reference it immediately.
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            # If the LLM is unavailable (rate-limited or offline), write a
            # helpful local template rather than a vague placeholder so the
            # user can continue working without waiting for the API.
            def _local_template(fname: str, description: str, lowered_req: str) -> str:
                title = description or "Generated file"
                if "fibonacci" in lowered_req or "fibo" in lowered_req:
                    return (
                        '"""' + title + '\nGenerated locally because LLM unavailable.\n"""\n\n'
                        'def fibonacci_series(n: int) -> list[int]:\n'
                        '    if n <= 0:\n'
                        '        return []\n'
                        '    seq = [0, 1]\n'
                        '    while len(seq) < n:\n'
                        '        seq.append(seq[-1] + seq[-2])\n'
                        '    return seq\n\n'
                        'def main() -> None:\n'
                        '    count = int(input("Enter how many Fibonacci numbers: "))\n'
                        '    print(" ".join(str(x) for x in fibonacci_series(count)))\n\n'
                        'if __name__ == "__main__":\n'
                        '    main()\n'
                    )
                if "convert" in lowered_req or "temperature" in lowered_req or "celsius" in lowered_req:
                    return (
                        '"""' + title + '\nGenerated locally because LLM unavailable.\n"""\n\n'
                        'def convert_celsius_to_fahrenheit(c: float) -> float:\n'
                        '    return (c * 9/5) + 32\n\n'
                        'def main() -> None:\n'
                        '    c = float(input("Enter temperature in Celsius: "))\n'
                        '    print(f"{c}°C = {convert_celsius_to_fahrenheit(c)}°F")\n\n'
                        'if __name__ == "__main__":\n'
                        '    main()\n'
                    )

                # Generic runnable template
                return (
                    '"""' + title + '\nGenerated locally because LLM unavailable.\n"""\n\n'
                    'def main() -> None:\n'
                    '    # TODO: implement: ' + (description or 'Generated file') + '\n'
                    '    print("This file was created locally. Edit to add functionality.")\n\n'
                    'if __name__ == "__main__":\n'
                    '    main()\n'
                )

            template = _local_template(filename, desc, lowered)
            target.write_text(template, encoding="utf-8")
            return str(target)
        except Exception:
            return None

    # Local fallback heuristics (no LLM available or non-Python file)
    content = ""
    if suffix == ".py":
        if "hello world" in lowered or ("hello" in lowered and "print" in lowered):
            content = 'print("hello world")\n'
        elif "print" in lowered:
            m = re.search(r"print\s*(?:['\"])?([^\n]+)(?:['\"])?", text, re.IGNORECASE)
            if m:
                to_print = m.group(1).strip().strip('"\'')
                content = f'print("{to_print}")\n'
            else:
                content = '# TODO: Generated file - implement\n'
        else:
            content = '"""' + (desc or "Generated file") + '"""\n\n'
    else:
        comment = "#" if suffix in {".py", ".sh", ".txt"} else "//"
        content = f"{comment} {desc or 'Generated file'}\n"

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return str(target)
    except Exception:
        return None


def edit_requested(text: str) -> bool:
    """Return True when the transcription requests editing a file."""
    return bool(re.search(r"\b(edit|change|modify|update|replace)\b", text, re.IGNORECASE))


def edit_file(text: str) -> str | None:
    """Perform a simple, local edit based on the transcription.

    This intentionally handles only a few common patterns (replace file
    contents with a print statement, or append a line). Returns the file
    path on success, or None on failure/no-action.
    """
    explicit = _extract_explicit_filenames(text)
    if not explicit:
        return None

    filename = explicit[0]
    target = WORKSPACE_DIR / filename
    if not target.exists():
        return None

    lowered = text.lower()

    # Pattern: edit <file> to print "..." (prefer quoted text)
    m = re.search(r'to print\s+[\'\"]([^\'\"]+)[\'\"]', text, re.IGNORECASE)
    if m:
        to_print = m.group(1).strip()
        new_content = f'print("{to_print}")\n'
    else:
        # Fallback: look for unquoted print text
        # Use greedy capture so we get the full remainder of the print text
        m2 = re.search(r"print\s*(?:['\"])?([^\n]+)(?:['\"])?", text, re.IGNORECASE)
        if m2:
            to_print = m2.group(1).strip().strip('"\'')
            new_content = f'print("{to_print}")\n'
        else:
            # Try a more permissive 'to print' capture (take rest of sentence)
            m3 = re.search(r'to print\s+(.+)', text, re.IGNORECASE)
            if m3:
                to_print = m3.group(1).strip()
                # strip trailing punctuation
                to_print = re.sub(r'[\.\?!]$', '', to_print).strip().strip('"\'')
                new_content = f'print("{to_print}")\n'
            else:
                new_content = None

    if new_content is not None:
        try:
            target.write_text(new_content, encoding="utf-8")
            return str(target)
        except Exception:
            return None

    # Fallback: append the instruction as a comment
    try:
        with target.open("a", encoding="utf-8") as fh:
            fh.write("\n# Edit requested: " + text.strip() + "\n")
        return str(target)
    except Exception:
        return None
