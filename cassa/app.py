"""Adw.Application bootstrap for Cassa."""

from __future__ import annotations

import os
from gettext import gettext as _

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import __version__  # noqa: E402

APP_ID = "io.github.mfat.Cassa"
_HERE = os.path.dirname(os.path.abspath(__file__))
# Compiled by Meson (or run.py) from resources/cassa.gresource.xml.
_GRESOURCE = os.path.join(_HERE, "cassa.gresource")
_ICON_DIR = os.path.join(_HERE, "resources", "icons")


def _register_resources() -> bool:
    """Load the bundled icons; False if this copy has no compiled bundle."""
    if not os.path.isfile(_GRESOURCE):
        return False
    try:
        Gio.Resource.load(_GRESOURCE)._register()
    except GLib.Error:
        return False
    return True


_HAVE_GRESOURCE = _register_resources()


def _adwaita_installed() -> bool:
    dirs = [GLib.get_user_data_dir(), *GLib.get_system_data_dirs()]
    paths = [os.path.join(d, "icons") for d in dirs]
    paths.append(os.path.expanduser("~/.icons"))
    return any(os.path.isfile(os.path.join(p, "Adwaita", "index.theme"))
               for p in paths)


def setup_icons(display: Gdk.Display) -> None:
    """Make the app draw the same icons on every desktop.

    Cassa's own icons are bundled under names no theme uses ("cassa-…"), so
    they always win. GTK's built-in widgets (spin buttons, search fields,
    window controls) name standard icons: those come from Adwaita, the
    theme libadwaita is designed with, whenever it is installed."""
    theme = Gtk.IconTheme.get_for_display(display)
    if _HAVE_GRESOURCE:
        theme.add_resource_path("/io/github/mfat/Cassa/icons")
    elif os.path.isdir(_ICON_DIR):
        theme.add_search_path(_ICON_DIR)
    settings = Gtk.Settings.get_for_display(display)
    if settings is not None and _adwaita_installed():
        settings.set_property("gtk-icon-theme-name", "Adwaita")


class CassaApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self._window = None

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        display = Gdk.Display.get_default()
        if display is not None:
            setup_icons(display)
        # The window icon, for desktops that show one, and so a copy that
        # isn't installed (AppImage) doesn't depend on a .desktop file.
        Gtk.Window.set_default_icon_name(APP_ID)
        for name, callback, accels in (
                ("settings", self._on_settings, ["<Control>comma"]),
                ("about", self._on_about, []),
                ("quit", lambda *_a: self.quit(), ["<Control>q"])):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
            if accels:
                self.set_accels_for_action(f"app.{name}", accels)

    def do_activate(self) -> None:
        if self._window is None:
            from .window import CassaWindow
            self._window = CassaWindow(self)
        self._window.present()

    def _on_settings(self, *_a) -> None:
        page = getattr(self._window, "page", None)
        if page is not None:
            page._open_settings()

    def _on_about(self, *_a) -> None:
        about = Adw.AboutDialog(
            application_name="Cassa",
            application_icon=APP_ID,
            version=__version__,
            developer_name="Mehdi",
            comments=_("Manage Docker and Podman, locally or over SSH"),
            website="https://github.com/mfat/cassa",
            issue_url="https://github.com/mfat/cassa/issues",
            license_type=Gtk.License.GPL_3_0,
            copyright="© 2026 mFat",
        )
        about.add_acknowledgement_section(
            _("Based on"), ["SSH Pilot https://github.com/mfat/sshpilot"])
        about.add_legal_section(
            _("Icons"), None, Gtk.License.CUSTOM,
            _("Most icons are from the Adwaita icon theme by the GNOME "
              "Project, licensed under LGPL-3.0 or CC-BY-SA-3.0."))
        about.add_legal_section(
            "gtkghostty", None, Gtk.License.LGPL_2_1, None)
        about.present(self._window)


def main(argv=None) -> int:
    import sys
    return CassaApplication().run(argv if argv is not None else sys.argv)
