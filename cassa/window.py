"""Main application window: a tabbed shell hosting the Docker Console page (the container manager) plus
any interactive terminal tabs, with a toast overlay for notifications."""

from __future__ import annotations

from gettext import gettext as _
from typing import Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gio, GLib, Gtk, Adw  # noqa: E402

from .connections import ConnectionRegistry
from .context import AppContext
from .page import DockerConsolePage
from .settings import Settings
from .theme_selector import apply_style, create_style_switcher, normalize_style


class CassaWindow(Adw.ApplicationWindow):
    # The narrowest the compact layout fits in (half a 1366 px screen).
    MIN_WIDTH = 680
    MIN_HEIGHT = 500

    def __init__(self, application: Adw.Application,
                 registry: Optional[ConnectionRegistry] = None,
                 settings: Optional[Settings] = None) -> None:
        super().__init__(application=application)
        self.set_title("Cassa")
        self.set_default_size(1000, 680)

        self._settings = settings or Settings()
        self._registry = registry or ConnectionRegistry(self._settings)
        self.ctx = AppContext(self._registry, self._settings, window=self)

        self._tab_view = Adw.TabView()
        # Only shown once a terminal tab joins the console page. Autohide
        # can't do this: it never hides a bar with a pinned tab, and the
        # console page is pinned, so the bar would always show its icon.
        tab_bar = Adw.TabBar(view=self._tab_view, autohide=False,
                             visible=False)
        self._tab_view.connect(
            "notify::n-pages",
            lambda view, _p: tab_bar.set_visible(view.get_n_pages() > 1))

        header = Adw.HeaderBar()
        header.set_title_widget(Adw.WindowTitle(title="Cassa", subtitle=""))
        # Light / dark / follow-system, remembered between runs.
        style = normalize_style(self._settings.get("style", "default"))
        apply_style(style)
        style_action = Gio.SimpleAction.new_stateful(
            "style", GLib.VariantType.new("s"), GLib.Variant("s", style))
        style_action.connect("change-state", self._on_style_changed)
        self.add_action(style_action)

        menu = Gio.Menu()
        style_section = Gio.Menu()
        style_item = Gio.MenuItem()
        style_item.set_attribute_value("custom",
                                       GLib.Variant("s", "style-switcher"))
        style_section.append_item(style_item)
        menu.append_section(None, style_section)
        section = Gio.Menu()
        section.append(_("_Settings"), "app.settings")
        section.append(_("_About Cassa"), "app.about")
        menu.append_section(None, section)
        main_menu = Gtk.MenuButton(icon_name="cassa-open-menu-symbolic",
                                   menu_model=menu, primary=True)
        main_menu.set_tooltip_text(_("Main Menu"))
        main_menu.get_popover().add_child(create_style_switcher(),
                                          "style-switcher")
        header.pack_end(main_menu)

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(header)
        toolbar.add_top_bar(tab_bar)

        self._toast_overlay = Adw.ToastOverlay()
        self._toast_overlay.set_child(self._tab_view)
        toolbar.set_content(self._toast_overlay)
        self.set_content(toolbar)

        # Don't close the main page tab via the terminal-tab close machinery.
        self._tab_view.connect("close-page", self._on_close_page)

        # Opens on the host used last time (Local the first time).
        page = DockerConsolePage(self.ctx, initial_host=None)
        self.page = page
        self._page_tab = self._tab_view.append(page)
        self._page_tab.set_title("Cassa")
        self._page_tab.set_icon(Gio.ThemedIcon.new("io.github.mfat.Cassa"))
        # Pinned: it can't be closed, so its tab shows no close button (it
        # had one that did nothing), and it stays first.
        self._tab_view.set_page_pinned(self._page_tab, True)

        # Narrow windows get the page's narrow (or compact) layout. With
        # breakpoints the window's minimum size is set here, not by its
        # content: every layout must fit in MIN_WIDTH.
        self.set_size_request(self.MIN_WIDTH, self.MIN_HEIGHT)
        self._applied: set = set()
        for name, width in (("narrow", page.NARROW_WIDTH),
                            ("compact", page.COMPACT_WIDTH)):
            bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(
                f"max-width: {width}px"))
            bp.connect("apply", self._on_breakpoint, name, True)
            bp.connect("unapply", self._on_breakpoint, name, False)
            self.add_breakpoint(bp)

    def _on_style_changed(self, action: Gio.SimpleAction,
                          value: GLib.Variant) -> None:
        style = normalize_style(value.get_string())
        action.set_state(GLib.Variant("s", style))
        apply_style(style)
        self._settings.set("style", style)

    def _on_breakpoint(self, _bp: Adw.Breakpoint, name: str, on: bool) -> None:
        # Only one breakpoint applies at a time, so going from narrow to
        # compact unapplies one and applies the other: lay out once, after.
        (self._applied.add if on else self._applied.discard)(name)
        if not getattr(self, "_layout_queued", False):
            self._layout_queued = True
            GLib.idle_add(self._apply_layout)

    def _apply_layout(self) -> bool:
        self._layout_queued = False
        self.page.set_layout("narrow" in self._applied,
                             "compact" in self._applied)
        return False

    # -- terminal tabs ----------------------------------------------------
    def add_terminal_tab(self, widget: Gtk.Widget, title: str) -> Adw.TabPage:
        page = self._tab_view.append(widget)
        page.set_title(title)
        self._tab_view.set_selected_page(page)
        return page

    def _on_close_page(self, view: Adw.TabView, page: Adw.TabPage) -> bool:
        # Terminal tabs close normally; the console page can't be closed.
        view.close_page_finish(page, page is not self._page_tab)
        return True  # we handled it

    # -- notifications ----------------------------------------------------
    def toast(self, message: str) -> None:
        toast = Adw.Toast.new(message)
        # Messages carry Docker output ("<none>", "a && b"): plain text, not
        # Pango markup (use-markup exists from libadwaita 1.4).
        if hasattr(toast, "set_use_markup"):
            toast.set_use_markup(False)
        self._toast_overlay.add_toast(toast)
