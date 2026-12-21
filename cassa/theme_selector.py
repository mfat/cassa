"""Light / dark / follow-system style switcher for the main menu.

Three round swatches at the top of the menu, as in Ptyxis and SSH Pilot.
Each one is bound to the window's ``win.style`` action, whose state is the
chosen style: ``default`` (follow the system), ``light`` or ``dark``.
"""

from __future__ import annotations

from gettext import gettext as _

from gi.repository import Adw, Gdk, GLib, Gtk

STYLES = ("default", "light", "dark")
_SCHEMES = {
    "default": Adw.ColorScheme.DEFAULT,
    "light": Adw.ColorScheme.FORCE_LIGHT,
    "dark": Adw.ColorScheme.FORCE_DARK,
}

_CSS = b"""
box.style-switcher { padding: 12px; }
box.style-switcher checkbutton.style-choice {
  border-radius: 999px;
  box-shadow: 0 0 0 1px alpha(currentColor, 0.25);
  min-width: 44px;
  min-height: 44px;
  padding: 0;
}
box.style-switcher checkbutton.follow {
  background-image: linear-gradient(to bottom right, #fff 49.99%, #202020 50.01%);
}
box.style-switcher checkbutton.light { background: #fff; }
box.style-switcher checkbutton.dark { background: #202020; }
box.style-switcher checkbutton.style-choice radio {
  -gtk-icon-source: none;
  border: none;
  background: none;
  box-shadow: none;
  min-width: 12px;
  min-height: 12px;
  transform: translate(27px, 14px);
  padding: 2px;
}
box.style-switcher checkbutton.style-choice radio:checked {
  -gtk-icon-source: -gtk-icontheme("cassa-object-select-symbolic");
  background: @accent_bg_color;
  color: @accent_fg_color;
}
"""
_css_installed = False


def normalize_style(value: object) -> str:
    """A known style key; anything else means follow the system."""
    value = str(value or "").lower()
    return value if value in STYLES else "default"


def apply_style(style: str) -> None:
    Adw.StyleManager.get_default().set_color_scheme(
        _SCHEMES[normalize_style(style)])


def _install_css() -> None:
    global _css_installed
    display = Gdk.Display.get_default()
    if _css_installed or display is None:
        return
    provider = Gtk.CssProvider()
    provider.load_from_data(_CSS)
    Gtk.StyleContext.add_provider_for_display(
        display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    _css_installed = True


def create_style_switcher(action_name: str = "win.style") -> Gtk.Widget:
    """The row of three swatches, bound to *action_name*."""
    _install_css()
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12,
                  hexpand=True)
    box.add_css_class("style-switcher")
    first = None
    for style, css_class, tooltip in (
            ("default", "follow", _("Follow System Style")),
            ("light", "light", _("Light Style")),
            ("dark", "dark", _("Dark Style"))):
        button = Gtk.CheckButton(hexpand=True, halign=Gtk.Align.CENTER,
                                 focus_on_click=False, tooltip_text=tooltip)
        button.add_css_class("style-choice")
        button.add_css_class(css_class)
        button.update_property([Gtk.AccessibleProperty.LABEL], [tooltip])
        button.set_action_name(action_name)
        button.set_action_target_value(GLib.Variant("s", style))
        if first is None:
            first = button
        else:
            button.set_group(first)
        box.append(button)
    return box
