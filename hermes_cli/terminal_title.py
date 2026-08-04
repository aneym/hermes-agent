"""Best-effort terminal titles for classic CLI sessions."""

from __future__ import annotations

import os
import re
import threading


_emitted_titles: dict[str, str] = {}
_last_written = ""
_title_lock = threading.Lock()


def _sanitize_title(title: str, max_length: int) -> str:
    without_controls = "".join(
        " " if ord(character) < 0x20 or ord(character) == 0x7F else character
        for character in title
    )
    sanitized = re.sub(r"\s+", " ", without_controls).strip()
    if len(sanitized) > max_length:
        return f"{sanitized[:max_length - 1]}…"
    return sanitized


def _emit_terminal_title_locked(title: str) -> bool:
    global _last_written

    sanitized = _sanitize_title(title, 80)
    if not sanitized:
        return False
    if sanitized == _last_written:
        return True

    payload = f"\x1b]0;{sanitized}\x07".encode()
    try:
        fd = os.open("/dev/tty", os.O_WRONLY | os.O_NOCTTY)
        try:
            os.write(fd, payload)
        finally:
            os.close(fd)
    except Exception:
        try:
            if not os.isatty(1):
                return False
            os.write(1, payload)
        except Exception:
            return False

    _last_written = sanitized
    return True


def emit_terminal_title(title: str) -> None:
    """Write OSC 0 directly so prompt rendering cannot strip or buffer it."""
    try:
        with _title_lock:
            _emit_terminal_title_locked(title)
    except Exception:
        pass


def derive_provisional_title(message: str) -> str:
    """Build the short first-turn title used until auto-title completes."""
    return _sanitize_title(message, 58)


def emit_title_for_session(session_id: str, title: str) -> None:
    """Record real session titles separately from the terminal's current title."""
    try:
        with _title_lock:
            if not _emit_terminal_title_locked(title):
                return
            _emitted_titles[session_id] = title
    except Exception:
        pass


def has_title_for_session(session_id: str) -> bool:
    """Report whether this process already emitted a real session title."""
    with _title_lock:
        return session_id in _emitted_titles


def clear_title_for_session(session_id: str) -> None:
    """Forget a completed session when the CLI rotates to a fresh chat."""
    with _title_lock:
        _emitted_titles.pop(session_id, None)
