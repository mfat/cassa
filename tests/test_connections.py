"""Connection registry is seeded with a local connection."""

from docker_console.connections import ConnectionRegistry, LOCAL_NICKNAME
from docker_console.transport.local import LocalTransport


def test_registry_seeded_with_local():
    reg = ConnectionRegistry()
    local = reg.get(LOCAL_NICKNAME)
    assert local is not None
    assert local.kind == "local"
    assert local.label == "Local Docker"
    assert isinstance(local.transport, LocalTransport)
    assert isinstance(reg.transport_for(LOCAL_NICKNAME), LocalTransport)
    assert LOCAL_NICKNAME in {c.nickname for c in reg.all()}


def test_unknown_connection_is_none():
    reg = ConnectionRegistry()
    assert reg.get("ghost") is None
    assert reg.transport_for("ghost") is None


# --- saved SSH hosts ---------------------------------------------------------

import pytest  # noqa: E402

from docker_console.connections import HostSpec  # noqa: E402
from docker_console.settings import Settings  # noqa: E402
from docker_console.transport.ssh import SSHTransport  # noqa: E402


def _nicks(reg):
    return [c.nickname for c in reg.all()]


def test_added_hosts_persist_and_reload(tmp_path):
    path = str(tmp_path / "s.json")
    reg = ConnectionRegistry(Settings(path))
    conn = reg.save_host(HostSpec("web", "web.example", "deploy", 2222, "~/.ssh/k"))
    assert conn.protocol == "ssh" and conn.display_name == "web"
    assert isinstance(conn.transport, SSHTransport)
    reg.save_host(HostSpec("db", "10.0.0.5"))

    again = ConnectionRegistry(Settings(path))
    assert _nicks(again) == [LOCAL_NICKNAME, "web", "db"]
    spec = again.get("web").spec
    assert (spec.host, spec.user, spec.port, spec.key_file) == (
        "web.example", "deploy", 2222, "~/.ssh/k")
    assert spec.destination == "deploy@web.example:2222"


def test_edit_keeps_position_and_can_rename(tmp_path):
    reg = ConnectionRegistry(Settings(str(tmp_path / "s.json")))
    reg.save_host(HostSpec("a", "a.example"))
    reg.save_host(HostSpec("b", "b.example"))
    reg.save_host(HostSpec("a2", "a.example", port=2200), replacing="a")
    assert _nicks(reg) == [LOCAL_NICKNAME, "a2", "b"]
    assert reg.get("a") is None and reg.get("a2").spec.port == 2200


def test_names_must_be_unique_and_not_local(tmp_path):
    reg = ConnectionRegistry(Settings(str(tmp_path / "s.json")))
    reg.save_host(HostSpec("web", "w"))
    with pytest.raises(ValueError):
        reg.save_host(HostSpec("web", "other"))
    with pytest.raises(ValueError):
        reg.save_host(HostSpec("Local", "x"))
    assert not reg.name_taken("web", ignore="web")  # editing keeps its name


def test_remove_host_but_never_local(tmp_path):
    path = str(tmp_path / "s.json")
    reg = ConnectionRegistry(Settings(path))
    reg.save_host(HostSpec("web", "w"))
    assert not reg.remove_host(LOCAL_NICKNAME)
    assert reg.remove_host("web")
    assert _nicks(ConnectionRegistry(Settings(path))) == [LOCAL_NICKNAME]


def test_broken_saved_entries_are_skipped(tmp_path):
    settings = Settings(str(tmp_path / "s.json"))
    settings.set("hosts", [{"name": "ok", "host": "h"}, {"name": "", "host": "x"},
                           {"name": "p", "host": "h", "port": "nope"}, "junk"])
    assert _nicks(ConnectionRegistry(settings)) == [LOCAL_NICKNAME, "ok"]
