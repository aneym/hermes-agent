"""Unit tests for classic CLI terminal titles."""

from __future__ import annotations

import os

import pytest

from hermes_cli import terminal_title


@pytest.fixture(autouse=True)
def clear_title_state():
    with terminal_title._title_lock:
        terminal_title._emitted_titles.clear()
        terminal_title._last_written = ""
    yield
    with terminal_title._title_lock:
        terminal_title._emitted_titles.clear()
        terminal_title._last_written = ""


def test_emit_terminal_title_sanitizes_and_truncates(monkeypatch):
    writes = []
    monkeypatch.setattr(os, "open", lambda path, flags: 9)
    monkeypatch.setattr(os, "write", lambda fd, payload: writes.append((fd, payload)))
    monkeypatch.setattr(os, "close", lambda fd: None)

    terminal_title.emit_terminal_title(f"  hello\n\tworld  {'x' * 100}")

    payload = writes[0][1]
    assert payload.startswith(b"\x1b]0;hello world ")
    assert payload.endswith("…\x07".encode())
    assert len(payload.removeprefix(b"\x1b]0;").removesuffix(b"\x07").decode()) == 80


def test_emit_terminal_title_writes_exact_osc_bytes_to_dev_tty(monkeypatch):
    opened = []
    writes = []
    closed = []
    monkeypatch.setattr(os, "open", lambda path, flags: opened.append((path, flags)) or 17)
    monkeypatch.setattr(os, "write", lambda fd, payload: writes.append((fd, payload)))
    monkeypatch.setattr(os, "close", lambda fd: closed.append(fd))

    terminal_title.emit_terminal_title("Live chat")

    assert opened == [("/dev/tty", os.O_WRONLY | os.O_NOCTTY)]
    assert writes == [(17, b"\x1b]0;Live chat\x07")]
    assert closed == [17]


def test_emit_terminal_title_falls_back_only_for_tty_stdout(monkeypatch):
    writes = []
    monkeypatch.setattr(os, "open", lambda path, flags: (_ for _ in ()).throw(OSError()))
    monkeypatch.setattr(os, "write", lambda fd, payload: writes.append((fd, payload)))
    monkeypatch.setattr(os, "isatty", lambda fd: True)

    terminal_title.emit_terminal_title("fallback")
    assert writes == [(1, b"\x1b]0;fallback\x07")]

    writes.clear()
    monkeypatch.setattr(os, "isatty", lambda fd: False)
    terminal_title.emit_terminal_title("ignored")
    assert writes == []


def test_emit_terminal_title_swallows_output_failures(monkeypatch):
    monkeypatch.setattr(os, "open", lambda path, flags: (_ for _ in ()).throw(OSError()))
    monkeypatch.setattr(os, "isatty", lambda fd: True)
    monkeypatch.setattr(os, "write", lambda fd, payload: (_ for _ in ()).throw(OSError()))

    terminal_title.emit_terminal_title("safe")


def test_derive_provisional_title_collapses_whitespace_and_truncates():
    title = terminal_title.derive_provisional_title(f"  hello\n world  {'x' * 100}")

    assert title.startswith("hello world ")
    assert title.endswith("…")
    assert len(title) == 58


def test_emit_terminal_title_strips_control_byte_injection(monkeypatch):
    writes = []
    monkeypatch.setattr(os, "open", lambda path, flags: 9)
    monkeypatch.setattr(os, "write", lambda fd, payload: writes.append((fd, payload)))
    monkeypatch.setattr(os, "close", lambda fd: None)

    terminal_title.emit_terminal_title("foo\x07bar\x1b]0;evil")

    assert writes == [(9, b"\x1b]0;foo bar ]0;evil\x07")]
    title_payload = writes[0][1][len(b"\x1b]0;"):-1]
    assert b"\x07" not in title_payload
    assert b"\x1b" not in title_payload


def test_emit_title_for_session_skips_empty_title(monkeypatch):
    writes = []
    monkeypatch.setattr(os, "open", lambda path, flags: 9)
    monkeypatch.setattr(os, "write", lambda fd, payload: writes.append((fd, payload)))
    monkeypatch.setattr(os, "close", lambda fd: None)

    terminal_title.emit_title_for_session("one", " \n ")

    assert writes == []
    assert not terminal_title.has_title_for_session("one")


def test_session_switch_restores_previous_title(monkeypatch):
    writes = []
    monkeypatch.setattr(os, "open", lambda path, flags: 9)
    monkeypatch.setattr(os, "write", lambda fd, payload: writes.append(payload))
    monkeypatch.setattr(os, "close", lambda fd: None)

    terminal_title.emit_title_for_session("a", "Title A")
    terminal_title.emit_title_for_session("b", "Title B")
    terminal_title.emit_title_for_session("a", "Title A")

    assert writes == [
        b"\x1b]0;Title A\x07",
        b"\x1b]0;Title B\x07",
        b"\x1b]0;Title A\x07",
    ]


def test_fallback_does_not_block_cached_session_restore(monkeypatch):
    writes = []
    monkeypatch.setattr(os, "open", lambda path, flags: 9)
    monkeypatch.setattr(os, "write", lambda fd, payload: writes.append(payload))
    monkeypatch.setattr(os, "close", lambda fd: None)

    terminal_title.emit_title_for_session("a", "Title A")
    terminal_title.emit_terminal_title("hermes")
    terminal_title.emit_title_for_session("a", "Title A")

    assert writes == [
        b"\x1b]0;Title A\x07",
        b"\x1b]0;hermes\x07",
        b"\x1b]0;Title A\x07",
    ]


def test_clear_title_for_session_removes_provisional_gate(monkeypatch):
    monkeypatch.setattr(os, "open", lambda path, flags: 9)
    monkeypatch.setattr(os, "write", lambda fd, payload: None)
    monkeypatch.setattr(os, "close", lambda fd: None)

    terminal_title.emit_title_for_session("one", "Title")
    terminal_title.clear_title_for_session("one")

    assert not terminal_title.has_title_for_session("one")
