"""
voice/keyboard_listener.py
Keyboard listener for hold-Space-to-record and Q-to-quit controls.
"""

from __future__ import annotations

from threading import Event

try:
    from pynput import keyboard
except ImportError as exc:  # pragma: no cover - depends on environment
    keyboard = None
    _IMPORT_ERROR = exc
else:
    _IMPORT_ERROR = None


_listener = None
_space_down = False
_stop_event = Event()


def _is_space(key) -> bool:
    return key == keyboard.Key.space


def _is_quit(key) -> bool:
    return key == keyboard.Key.esc or getattr(key, "char", None) in {"q", "Q"}


def start_listener(on_press, on_release):
    """Start the global keyboard listener and return the listener thread."""
    global _listener, _space_down

    if keyboard is None:
        raise RuntimeError(f"pynput is not available: {_IMPORT_ERROR}")

    _space_down = False
    _stop_event.clear()

    def _on_press(key):
        global _space_down
        if _is_quit(key):
            _stop_event.set()
            return False
        if _is_space(key) and not _space_down:
            _space_down = True
            on_press()

    def _on_release(key):
        global _space_down
        if _is_space(key) and _space_down:
            _space_down = False
            on_release()

    _listener = keyboard.Listener(on_press=_on_press, on_release=_on_release)
    _listener.start()
    return _listener


def stop_listener() -> None:
    """Stop the active keyboard listener if one is running."""
    global _listener
    _stop_event.set()
    if _listener is not None:
        try:
            _listener.stop()
        finally:
            _listener = None