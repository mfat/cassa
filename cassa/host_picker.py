"""The host menu: pick Local or a saved SSH host, add, edit or remove hosts.

Stands in for sshpilot's host picker (same ``show_host_picker`` call from the
page). The add/edit/remove parts reach the connection registry and the page
through the window (``window.ctx.registry`` / ``window.page``).
"""

from __future__ import annotations

from gettext import gettext as _
from typing import Any, Callable, List, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from .connections import (  # noqa: E402
    AUTH_KEY, AUTH_PASSWORD, LOCAL_NICKNAME, HostSpec)


def _registry(window: Any) -> Any:
    ctx = getattr(window, "ctx", None)
    return getattr(ctx, "registry", None)


def show_host_picker(parent: Optional[Gtk.Window], anchor: Gtk.Widget,
                     on_picked: Callable[[Any], None], *,
                     toast: Optional[Callable[[str], None]] = None,
                     connections: Optional[List[Any]] = None) -> None:
    window = anchor.get_root()
    registry = _registry(window)
    page = getattr(window, "page", None)
    current = getattr(page, "_selected_nick", None)

    popover = Gtk.Popover()
    popover.set_parent(anchor)
    popover.connect("closed", lambda p: p.unparent())
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2,
                  margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
    box.set_size_request(280, -1)
    popover.set_child(box)

    for conn in connections or []:
        nick = getattr(conn, "nickname", "?")
        is_local = nick == LOCAL_NICKNAME
        saved = None if is_local or registry is None else registry.get(nick)
        spec = getattr(saved, "spec", None)

        row = Gtk.Box(spacing=4)
        pick = Gtk.Button()
        pick.add_css_class("flat")
        pick.set_hexpand(True)
        content = Gtk.Box(spacing=10)
        content.append(Gtk.Image.new_from_icon_name(
            "cassa-computer-symbolic" if is_local else "cassa-network-server-symbolic"))
        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        title = Gtk.Label(label=_("Local") if is_local else nick, xalign=0)
        title.set_ellipsize(3)  # Pango.EllipsizeMode.END
        labels.append(title)
        subtitle = _("This computer") if is_local else (
            spec.destination if spec else "")
        if subtitle:
            sub = Gtk.Label(label=subtitle, xalign=0)
            sub.add_css_class("dim-label")
            sub.add_css_class("caption")
            sub.set_ellipsize(3)
            labels.append(sub)
        labels.set_hexpand(True)
        content.append(labels)
        if nick == current:
            content.append(Gtk.Image.new_from_icon_name("cassa-object-select-symbolic"))
        pick.set_child(content)

        def _pick(_b: Gtk.Button, c: Any = conn) -> None:
            popover.popdown()
            on_picked(c)

        pick.connect("clicked", _pick)
        row.append(pick)

        if spec is not None:
            edit = Gtk.Button(icon_name="cassa-document-edit-symbolic",
                              tooltip_text=_("Edit host"))
            edit.add_css_class("flat")
            edit.set_valign(Gtk.Align.CENTER)

            def _edit(_b: Gtk.Button, s: HostSpec = spec) -> None:
                popover.popdown()
                show_host_dialog(window, editing=s)

            edit.connect("clicked", _edit)
            row.append(edit)

            remove = Gtk.Button(icon_name="cassa-user-trash-symbolic",
                                tooltip_text=_("Remove host"))
            remove.add_css_class("flat")
            remove.set_valign(Gtk.Align.CENTER)

            def _remove(_b: Gtk.Button, n: str = nick) -> None:
                popover.popdown()
                _confirm_remove(window, n)

            remove.connect("clicked", _remove)
            row.append(remove)
        box.append(row)

    if registry is not None:
        box.append(Gtk.Separator(margin_top=4, margin_bottom=4))
        add = Gtk.Button()
        add.add_css_class("flat")
        add.set_child(Adw.ButtonContent(icon_name="cassa-list-add-symbolic",
                                        label=_("Add host…"),
                                        halign=Gtk.Align.START))

        def _add(_b: Gtk.Button) -> None:
            popover.popdown()
            show_host_dialog(window)

        add.connect("clicked", _add)
        box.append(add)

    popover.popup()


def _confirm_remove(window: Any, nickname: str) -> None:
    dialog = Adw.AlertDialog(
        heading=_("Remove “{name}”?").format(name=nickname),
        body=_("It is removed from the host list. Nothing changes on the host."))
    dialog.add_response("cancel", _("Cancel"))
    dialog.add_response("remove", _("Remove"))
    dialog.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
    dialog.set_close_response("cancel")

    def _response(_d: Any, response: str) -> None:
        if response != "remove":
            return
        registry = _registry(window)
        page = getattr(window, "page", None)
        if registry is None or not registry.remove_host(nickname):
            return
        if page is None:
            return
        page._connections = page._list_hosts()
        if page._selected_nick == nickname:
            local = registry.get(LOCAL_NICKNAME)
            page._on_host_picked(local)

    dialog.connect("response", _response)
    dialog.present(window)


class HostDialog(Adw.Dialog):
    """Add or edit an SSH host. ``on_saved(spec)`` gets the validated host
    once Connect / Save is pressed; ``check_name(name)`` returns an error
    message for a name that can't be used, or ``None``."""

    def __init__(self, *, editing: Optional[HostSpec] = None,
                 check_name: Callable[[str], Optional[str]],
                 on_saved: Callable[[HostSpec], Optional[str]]) -> None:
        super().__init__(title=_("Edit Host") if editing else _("Add Host"))
        self.set_content_width(440)
        self._check_name = check_name
        self._on_saved = on_saved

        header = Adw.HeaderBar(show_end_title_buttons=False,
                               show_start_title_buttons=False)
        cancel = Gtk.Button(label=_("Cancel"))
        cancel.connect("clicked", lambda _b: self.close())
        header.pack_start(cancel)
        self._save_btn = Gtk.Button(label=_("Save") if editing else _("Connect"))
        self._save_btn.add_css_class("suggested-action")
        self._save_btn.connect("clicked", lambda _b: self._save())
        header.pack_end(self._save_btn)

        group = Adw.PreferencesGroup(
            description=_("The host needs docker or podman installed."))
        self._name = Adw.EntryRow(title=_("Name"))
        self._host = Adw.EntryRow(title=_("Address"))
        self._user = Adw.EntryRow(title=_("User (optional)"))
        self._port = Adw.EntryRow(title=_("Port"))
        self._port.set_input_purpose(Gtk.InputPurpose.DIGITS)
        self._auth = Adw.ComboRow(title=_("Log in with"))
        self._auth.set_model(Gtk.StringList.new(
            [_("SSH key or agent"), _("Password")]))
        self._auth.connect("notify::selected", lambda *_a: self._auth_changed())
        self._key = Adw.EntryRow(title=_("Key file (optional)"))
        browse = Gtk.Button(icon_name="cassa-folder-open-symbolic",
                            tooltip_text=_("Choose a key file"))
        browse.add_css_class("flat")
        browse.set_valign(Gtk.Align.CENTER)
        browse.connect("clicked", self._browse_key)
        self._key.add_suffix(browse)
        for row in (self._name, self._host, self._user, self._port):
            row.connect("changed", lambda *_a: self._validate())
            row.connect("entry-activated", lambda *_a: self._save())
            group.add(row)
        group.add(self._auth)
        self._key.connect("changed", lambda *_a: self._validate())
        self._key.connect("entry-activated", lambda *_a: self._save())
        group.add(self._key)
        self._auth_note = Gtk.Label(xalign=0, wrap=True)
        self._auth_note.add_css_class("dim-label")
        self._auth_note.add_css_class("caption")
        self._auth_note.set_margin_top(8)

        self._error = Gtk.Label(xalign=0, wrap=True, visible=False)
        self._error.add_css_class("error")
        self._error.set_margin_top(12)

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                       margin_top=12, margin_bottom=18,
                       margin_start=18, margin_end=18)
        body.append(group)
        body.append(self._auth_note)
        body.append(self._error)

        view = Adw.ToolbarView()
        view.add_top_bar(header)
        view.set_content(body)
        self.set_child(view)

        if editing is not None:
            self._name.set_text(editing.name)
            self._host.set_text(editing.host)
            self._user.set_text(editing.user)
            self._key.set_text(editing.key_file)
            self._port.set_text(str(editing.port))
            self._auth.set_selected(1 if editing.password_auth else 0)
        else:
            self._port.set_text("22")
        self._auth_changed()

    # -- form -------------------------------------------------------------
    def _spec(self) -> "tuple[Optional[HostSpec], Optional[str]]":
        name = self._name.get_text().strip()
        host = self._host.get_text().strip()
        user = self._user.get_text().strip()
        port_text = self._port.get_text().strip() or "22"
        if not name:
            return None, None
        problem = self._check_name(name)
        if problem:
            return None, problem
        if not host:
            return None, None
        if any(ch.isspace() for ch in host + user):
            return None, _("The address and user can't contain spaces.")
        if not port_text.isdigit() or not 0 < int(port_text) < 65536:
            return None, _("The port must be a number from 1 to 65535.")
        password = self._auth.get_selected() == 1
        return HostSpec(name, host, user, int(port_text),
                        "" if password else self._key.get_text().strip(),
                        AUTH_PASSWORD if password else AUTH_KEY), None

    def _auth_changed(self) -> None:
        password = self._auth.get_selected() == 1
        self._key.set_visible(not password)
        self._auth_note.set_label(
            _("Cassa asks for the password when it connects, and can remember "
              "it in your keyring.") if password else
            _("The host must accept your SSH key or agent without a password "
              "prompt."))
        self._validate()

    def _validate(self) -> Optional[HostSpec]:
        spec, problem = self._spec()
        self._error.set_label(problem or "")
        self._error.set_visible(bool(problem))
        self._save_btn.set_sensitive(spec is not None)
        return spec

    def _save(self) -> None:
        spec = self._validate()
        if spec is None:
            return
        problem = self._on_saved(spec)
        if problem:
            self._error.set_label(problem)
            self._error.set_visible(True)
            return
        self.close()

    def _browse_key(self, _btn: Gtk.Button) -> None:
        chooser = Gtk.FileDialog(title=_("Choose a key file"), modal=True)
        ssh_dir = Gio.File.new_for_path(
            __import__("os").path.expanduser("~/.ssh"))
        if ssh_dir.query_exists(None):
            chooser.set_initial_folder(ssh_dir)

        def _done(dlg: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
            try:
                picked = dlg.open_finish(result)
            except Exception:  # noqa: BLE001 — cancelled
                return
            if picked is not None and picked.get_path():
                self._key.set_text(picked.get_path())

        root = self.get_root()
        chooser.open(root if isinstance(root, Gtk.Window) else None, None, _done)


def show_host_dialog(window: Any, *, editing: Optional[HostSpec] = None) -> None:
    registry = _registry(window)
    if registry is None:
        return
    old_name = editing.name if editing else None

    def check_name(name: str) -> Optional[str]:
        if registry.name_taken(name, ignore=old_name):
            return _("A host named “{name}” already exists.").format(name=name)
        return None

    def on_saved(spec: HostSpec) -> Optional[str]:
        try:
            conn = registry.save_host(spec, replacing=old_name)
        except ValueError as exc:
            return str(exc)
        page = getattr(window, "page", None)
        if page is None:
            return None
        page._connections = page._list_hosts()

        def switch() -> bool:
            # After the form has closed: a password host asks for its
            # password now, and that prompt shouldn't sit on top of the form.
            if editing is None:
                page._on_host_picked(conn)          # connect to the new host
            elif page._selected_nick == old_name:
                # The open host changed: reload it under its (maybe new) name.
                page._selected_nick = conn.nickname
                page._on_host_changed()
            return False

        GLib.idle_add(switch)
        return None

    HostDialog(editing=editing, check_name=check_name,
               on_saved=on_saved).present(window)
