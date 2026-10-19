"""Real-GTK smoke (skips cleanly where GTK can't initialise)."""

import pytest


def _gtk_or_skip():
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Gtk, Adw
        if not isinstance(getattr(Gtk, "MAJOR_VERSION", None), int):
            pytest.skip("gi is stubbed")
        if not Gtk.init_check():
            pytest.skip("GTK cannot initialise (no display)")
        Adw.init()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"GTK unavailable: {exc}")


def _ctx(tmp_path):
    from docker_console.connections import ConnectionRegistry
    from docker_console.context import AppContext
    from docker_console.settings import Settings
    return AppContext(ConnectionRegistry(), Settings(str(tmp_path / "s.json")))


def test_page_builds_seven_tabs(tmp_path):
    _gtk_or_skip()
    from docker_console.page import DockerConsolePage
    from docker_console.connections import LOCAL_NICKNAME

    page = DockerConsolePage(_ctx(tmp_path), initial_host=LOCAL_NICKNAME)
    names = []
    child = page._stack.get_first_child()
    while child is not None:
        names.append(page._stack.get_page(child).get_name())
        child = child.get_next_sibling()
    assert names == ["containers", "logs", "stats", "images",
                     "volumes", "networks", "compose"]
    # Local connection: no "via SSH" caption, friendly host label.
    assert page._via_label.get_label() == ""
    assert page._host_label.get_label() == "Local Docker"
    assert page._refresh_interval() == 10


def _visible_rows(listbox):
    n = 0
    child = listbox.get_first_child()
    while child is not None:
        n += child.get_visible()
        child = child.get_next_sibling()
    return n


def test_list_tabs_have_filter_entries(tmp_path):
    """Images, volumes, networks and compose filter like containers do."""
    _gtk_or_skip()
    from docker_console.page import DockerConsolePage
    from docker_console.connections import LOCAL_NICKNAME

    page = DockerConsolePage(_ctx(tmp_path), initial_host=LOCAL_NICKNAME)
    cases = [
        (page._on_images, page._images_search, page._images_list,
         page._images_placeholder,
         [{"Repository": "nginx", "Tag": "latest", "ID": "aaa111"},
          {"Repository": "postgres", "Tag": "16", "ID": "bbb222"},
          {"Repository": "redis", "Tag": "7", "ID": "ccc333"}],
         "postgres:16"),
        (page._on_volumes, page._volumes_search, page._volumes_list,
         page._volumes_placeholder,
         [{"Name": "pgdata", "Driver": "local"},
          {"Name": "cache", "Driver": "local"}],
         "PGDATA"),
        (page._on_networks, page._networks_search, page._networks_list,
         page._networks_placeholder,
         [{"Name": "bridge", "Driver": "bridge", "ID": "n1"},
          {"Name": "app_net", "Driver": "overlay", "ID": "n2"}],
         "overlay"),
        (page._on_compose, page._compose_search, page._compose_list,
         page._compose_placeholder,
         [{"Name": "shop", "Status": "running(2)", "ConfigFiles": "/a.yml"},
          {"Name": "blog", "Status": "exited(1)", "ConfigFiles": "/b.yml"}],
         "exited"),
    ]
    for on_rows, search, listbox, ph, rows, query in cases:
        search.set_text(query)
        on_rows(rows, None)  # a refresh keeps the active filter
        assert _visible_rows(listbox) == 1, query
        assert not ph.get_visible()
        search.set_text("no-such-thing")
        search.emit("search-changed")
        assert _visible_rows(listbox) == 0
        assert ph.get_visible()
        assert ph._label.get_text().startswith("No matching")
        search.set_text("")
        search.emit("search-changed")
        assert _visible_rows(listbox) == len(rows)
        assert not ph.get_visible()
