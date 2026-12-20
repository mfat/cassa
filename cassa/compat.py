"""Stand-ins for the sshpilot helpers the Docker Console UI imports.

The page/tab/dialog modules are kept as close as possible to the sshpilot
plugin they come from, so syncing a newer version is mostly a copy. The few
things they took from sshpilot itself live here instead:

* :func:`N_` — mark a string for translation without translating it;
* :func:`install_esc_to_close` — Escape closes an ``Adw.Window``;
* :func:`open_url_in_browser` — open a URL in the default browser;
* :func:`show_ssh_password_dialog` — a blocking password prompt (used here
  for the sudo password);
* :func:`local_command_line` / :func:`windows` — how local commands are
  quoted (POSIX ``sh`` only in this app).
"""

from __future__ import annotations

import logging
import shlex
from gettext import gettext as _
from typing import Any, Optional, Sequence

logger = logging.getLogger(__name__)


def N_(message: str) -> str:
    """Mark *message* for extraction; translated where it is displayed."""
    return message


def windows() -> bool:
    """Local commands always run under ``sh`` in this app."""
    return False


def local_command_line(argv: Sequence[str]) -> str:
    """*argv* quoted for the ``sh -lc`` that runs local commands."""
    return shlex.join(list(argv))


def install_esc_to_close(window: Any) -> None:
    """Make Escape close *window* (bubble phase, so a search entry that
    consumes Escape itself still wins)."""
    from gi.repository import Gtk

    controller = Gtk.ShortcutController()
    controller.add_shortcut(
        Gtk.Shortcut.new(
            Gtk.ShortcutTrigger.parse_string("Escape"),
            Gtk.CallbackAction.new(lambda *_a: (window.close(), True)[1]),
        )
    )
    window.add_controller(controller)


def open_url_in_browser(url: str) -> bool:
    """Open *url* in the default browser (portal-friendly first)."""
    try:
        from gi.repository import Gio

        Gio.AppInfo.launch_default_for_uri(url, None)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.debug("Default URI handler failed for %s: %s", url, exc)
    try:
        import webbrowser

        return bool(webbrowser.open(url))
    except Exception as exc:  # noqa: BLE001
        logger.error("Failed to open %s in a browser: %s", url, exc)
        return False


def show_ssh_password_dialog(
    *,
    from_widget: Any = None,
    parent_window: Any = None,
    display_name: str = "",
    heading: Optional[str] = None,
    body: Optional[str] = None,
    error: Optional[str] = None,
    allow_store: Optional[bool] = None,
    store_label: Optional[str] = None,
    on_store: Optional[Any] = None,
    **_ignored: Any,
) -> Optional[str]:
    """Ask for a password and block until the dialog is dismissed.

    Returns the password, or ``None`` when cancelled. Runs a nested main
    loop, so it must be called on the GTK main thread. With ``allow_store``
    a "Remember password" check is offered; when it is ticked, ``on_store``
    is called with the password (sshpilot's contract). ``error`` is shown
    under the entry (e.g. why the last attempt failed).
    """
    from gi.repository import Adw, GLib, Gtk

    parent = parent_window
    if parent is None and from_widget is not None:
        root = from_widget.get_root()
        parent = root if isinstance(root, Gtk.Widget) else None

    dialog = Adw.AlertDialog(
        heading=heading or _("Password required"),
        body=body or display_name,
    )
    dialog.add_response("cancel", _("Cancel"))
    dialog.add_response("ok", _("Unlock"))
    dialog.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
    dialog.set_default_response("ok")
    dialog.set_close_response("cancel")

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    entry = Gtk.PasswordEntry(show_peek_icon=True, activates_default=True)
    entry.set_property("placeholder-text", _("Password"))
    box.append(entry)
    if error:
        problem = Gtk.Label(label=error, xalign=0, wrap=True)
        problem.add_css_class("error")
        box.append(problem)
    remember = None
    if allow_store and on_store is not None:
        remember = Gtk.CheckButton(label=store_label or _("Remember password"))
        box.append(remember)
    dialog.set_extra_child(box)

    result: dict = {"password": None}
    loop = GLib.MainLoop()

    def _on_response(_d: Any, response: str) -> None:
        if response == "ok":
            result["password"] = entry.get_text() or None
        if loop.is_running():
            loop.quit()

    dialog.connect("response", _on_response)
    dialog.present(parent)
    entry.grab_focus()
    loop.run()
    password = result["password"]
    if password and remember is not None and remember.get_active():
        on_store(password)
    return password
