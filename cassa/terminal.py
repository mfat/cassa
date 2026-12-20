"""Terminal tabs for interactive/streamed docker commands.

Used for ``docker exec -it`` (needs a real PTY), ``logs -f``, ``pull`` and
``compose up/down``, locally and over ``ssh -t``.

The widget is gtkghostty (Ghostty's terminal core, as in SSH Pilot and
sshtune) when it is installed: the meson build puts a private copy in
``<libdir>/cassa`` (see ``build_config.py``), and ``run.py`` uses a local
build. Otherwise Vte is used, if present.

In a Flatpak the programs run on the host: gtkghostty gets a PTY made there
(:mod:`cassa.host_pty`); Vte spawns through ``flatpak-spawn --host``.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Callable, List, Optional

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

from .hostspawn import host_argv, in_flatpak  # noqa: E402

logger = logging.getLogger(__name__)

_FONT = "monospace 11"
_SCROLLBACK = 100_000

#: The bundled copy's libraries, dependency first (meson option gtkghostty).
_BUNDLED_LIBRARIES = ("libghostty-vt.so.1", "libgtkghostty-1.so.0")
_ghostty: Any = None


def _use_bundled_ghostty() -> None:
    """Prefer the copy the meson install put in <libdir>/cassa. A checkout
    has none: GI then looks where it always does (GI_TYPELIB_PATH, run.py)."""
    try:
        from .build_config import GTKGHOSTTY_LIBDIR as libdir
    except ImportError:
        return
    if not libdir or not os.path.isdir(libdir):
        return
    from .private_gi import use_private_libdir

    present = [name for name in _BUNDLED_LIBRARIES
               if os.path.exists(os.path.join(libdir, name))]
    use_private_libdir(libdir, present)


def ghostty_module() -> Any:
    """The GtkGhostty GI module, or None when it is not installed."""
    global _ghostty
    if _ghostty is None:
        if os.environ.get("CASSA_TERMINAL") == "vte":
            _ghostty = False
            return None
        try:
            _use_bundled_ghostty()
            gi.require_version("GtkGhostty", "1")
            from gi.repository import GtkGhostty

            _ghostty = GtkGhostty
            logger.debug("gtkghostty loaded from %s",
                         getattr(GtkGhostty, "__path__", "?"))
        except (ImportError, ValueError, OSError):
            logger.debug("gtkghostty is not available; trying Vte", exc_info=True)
            _ghostty = False
    return _ghostty or None


def _exit_note(status: int) -> bytes:
    return f"\r\n[process exited: {status}]\r\n".encode()


def _arm_autofill(watch: Callable[[Callable[[], None]], int],
                  unwatch: Callable[[int], None],
                  read_text: Callable[[], str],
                  send: Callable[[bytes], None],
                  prompt: str, response: str) -> None:
    """Type ``response`` + newline the first time ``prompt`` appears in the
    terminal (answers a ``sudo -p <sentinel>`` prompt without the password
    ever touching a command line)."""
    state = {"handler": 0}

    def _changed() -> None:
        if prompt not in read_text():
            return
        unwatch(state["handler"])
        send(f"{response}\n".encode())

    state["handler"] = watch(_changed)


# -- gtkghostty ------------------------------------------------------------
def _ghostty_terminal(gg: Any, argv: List[str], *, on_host: bool,
                      pty_prompt: Optional[str],
                      pty_response: Optional[str]) -> Gtk.Widget:
    term = gg.Terminal()
    term.set_scrollback_lines(_SCROLLBACK)
    term.set_font_desc(Pango.FontDescription(_FONT))
    term.set_hexpand(True)
    term.set_vexpand(True)
    term.set_focusable(True)
    columns, rows = term.get_columns() or 80, term.get_rows() or 24

    if on_host and in_flatpak():
        from .host_pty import HostPty

        pty = HostPty.spawn(argv, columns, rows)

        def send(data: bytes) -> None:
            pty.write_data(data)
    else:
        env = [f"{k}={v}" for k, v in os.environ.items() if k != "TERM"]
        env.append("TERM=xterm-256color")
        pty = gg.Pty.spawn(argv, env, None, columns, rows)

        def send(data: bytes) -> None:
            pty.write(GLib.Bytes.new(data))

    pty.attach(term)

    def _exited(_pty: Any, status: int) -> None:
        term.feed(GLib.Bytes.new(_exit_note(status)))

    pty.connect("exited", _exited)
    if pty_prompt and pty_response is not None:
        _arm_autofill(
            lambda cb: term.connect("contents-changed", lambda _t: cb()),
            term.disconnect, lambda: term.get_text() or "", send,
            pty_prompt, pty_response)
    term._cassa_pty = pty  # type: ignore[attr-defined]  # keep it alive
    term.connect("map", lambda t: t.grab_focus())
    return term


# -- Vte (fallback) --------------------------------------------------------
def _vte_text(term: Any) -> str:
    from gi.repository import Vte

    try:
        return term.get_text_format(Vte.Format.TEXT) or ""
    except Exception:  # noqa: BLE001 — Vte < 0.76
        try:
            text = term.get_text(None, None)
            return (text[0] if isinstance(text, tuple) else text) or ""
        except Exception:  # noqa: BLE001
            return ""


def _vte_terminal(argv: List[str], *, on_host: bool,
                  pty_prompt: Optional[str],
                  pty_response: Optional[str]) -> Gtk.Widget:
    gi.require_version("Vte", "3.91")
    from gi.repository import Vte

    term = Vte.Terminal()
    term.set_scrollback_lines(_SCROLLBACK)
    term.set_font(Pango.FontDescription(_FONT))
    term.set_hexpand(True)
    term.set_vexpand(True)

    def _exited(_t: Any, status: int) -> None:
        try:
            code = os.waitstatus_to_exitcode(status)
        except ValueError:
            code = status
        term.feed(_exit_note(code))

    term.connect("child-exited", _exited)
    if pty_prompt and pty_response is not None:
        _arm_autofill(
            lambda cb: term.connect("contents-changed", lambda _t: cb()),
            term.disconnect, lambda: _vte_text(term),
            lambda data: term.feed_child(data), pty_prompt, pty_response)

    term.spawn_async(
        Vte.PtyFlags.DEFAULT,
        None,                       # cwd
        host_argv(argv, terminal=True) if on_host else argv,
        None,                       # env
        GLib.SpawnFlags.SEARCH_PATH,
        None, None,                 # child setup + data
        -1,                         # timeout
        None,                       # cancellable
        None,                       # callback
    )

    scroller = Gtk.ScrolledWindow()
    scroller.set_child(term)
    return scroller


def make_terminal(argv: List[str], *, on_host: bool = True,
                  pty_prompt: Optional[str] = None,
                  pty_response: Optional[str] = None) -> Gtk.Widget:
    """A terminal widget running ``argv``. ``on_host``: the program is a
    host tool (docker, ssh), so in a Flatpak it runs outside the sandbox."""
    gg = ghostty_module()
    if gg is not None:
        return _ghostty_terminal(gg, argv, on_host=on_host,
                                 pty_prompt=pty_prompt, pty_response=pty_response)
    return _vte_terminal(argv, on_host=on_host,
                         pty_prompt=pty_prompt, pty_response=pty_response)


def open_local_terminal(window, argv: List[str], title: Optional[str] = None, *,
                        on_host: bool = True,
                        pty_prompt: Optional[str] = None,
                        pty_response: Optional[str] = None) -> bool:
    """Add a terminal tab to ``window`` running ``argv``. Returns True on success."""
    try:
        widget = make_terminal(argv, on_host=on_host, pty_prompt=pty_prompt,
                               pty_response=pty_response)
    except Exception:  # noqa: BLE001 — no terminal widget / spawn refused
        logger.warning("could not open a terminal for %s", argv[:1], exc_info=True)
        return False
    window.add_terminal_tab(widget, title or "Terminal")
    return True
