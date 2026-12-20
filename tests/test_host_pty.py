"""The Flatpak terminal path: a PTY made by the helper, driven from here.
Runs the helper with this Python instead of flatpak-spawn."""

import sys

import pytest


def _glib_or_skip():
    try:
        from gi.repository import GLib
        return GLib
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"GLib unavailable: {exc}")


class _FakeTerminal:
    def __init__(self):
        self.data = b""
        self.handlers = {}

    def connect(self, name, cb):
        self.handlers[name] = cb

    def get_columns(self):
        return 80

    def get_rows(self):
        return 24

    def feed_data(self, chunk):
        self.data += bytes(chunk)


def test_helper_runs_the_program_on_a_pty_and_reports_its_exit():
    GLib = _glib_or_skip()
    from cassa.host_pty import HostPty

    pty = HostPty.spawn(
        ["sh", "-c", "test -t 0 && test -t 1 && test -t 2 && echo on-a-tty; "
                     "stty size; read -r x; echo got=$x; exit 7"],
        100, 30, host_prefix=[sys.executable])
    term = _FakeTerminal()
    pty.attach(term)
    status = []
    loop = GLib.MainLoop()
    pty.connect("exited", lambda _p, code: (status.append(code), loop.quit()))
    pty.write_data(b"typed\n")
    GLib.timeout_add(10_000, loop.quit)
    loop.run()
    text = term.data.decode(errors="replace")
    assert status == [7]
    assert "on-a-tty" in text
    assert "24 80" in text          # attach() passed the terminal's size on
    assert "got=typed" in text
    assert not pty.is_running()
