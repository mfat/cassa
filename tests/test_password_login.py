"""SSH password hosts: the one-time pipe, saved auth, and the login flow."""

import os
import subprocess

import pytest

from cassa import askpass, hostspawn
from cassa.connections import AUTH_PASSWORD, ConnectionRegistry, HostSpec
from cassa.settings import Settings


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(hostspawn, "in_flatpak", lambda: False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    return tmp_path / "cassa"


def test_askpass_hands_the_password_to_the_helper_and_cleans_up(runtime):
    with askpass.OneTimePassword("pa ss'word") as env:
        assert "pa ss" not in " ".join(env.values())    # never in the env
        out = subprocess.run([env["SSH_ASKPASS"], "Password:"],
                             env={**os.environ, **env}, capture_output=True,
                             text=True, timeout=5)
        pipe = env["CASSA_ASKPASS_PIPE"]
        assert oct(os.stat(pipe).st_mode & 0o777) == "0o600"
    assert out.stdout == "pa ss'word\n"
    assert not os.path.exists(pipe)
    assert oct(os.stat(env["SSH_ASKPASS"]).st_mode & 0o777) == "0o700"


def test_askpass_unread_password_does_not_hang(runtime):
    with askpass.OneTimePassword("never read") as env:
        pipe = env["CASSA_ASKPASS_PIPE"]
    assert not os.path.exists(pipe)


def test_auth_is_saved_and_password_hosts_get_a_persistent_connection(tmp_path):
    path = str(tmp_path / "s.json")
    reg = ConnectionRegistry(Settings(path))
    reg.save_host(HostSpec("pw", "h", "u", auth=AUTH_PASSWORD))
    reg.save_host(HostSpec("key", "k"))
    again = ConnectionRegistry(Settings(path))
    pw, key = again.get("pw"), again.get("key")
    assert pw.spec.password_auth and pw.transport.password_auth
    assert not key.spec.password_auth
    argv = " ".join(pw.transport.command_argv("true"))
    assert "ControlPersist=yes" in argv and "BatchMode=yes" in argv
    assert "ControlPersist=60" in " ".join(key.transport.command_argv("true"))


def test_old_saved_hosts_default_to_key_login():
    assert HostSpec.from_dict({"name": "a", "host": "h"}).auth == "key"


class _FakeTransport:
    def __init__(self, good):
        self.good, self.up, self.tries = good, False, []

    def connected(self):
        return self.up

    def login(self, password):
        self.tries.append(password)
        if password == self.good:
            self.up = True
            return None
        return "Permission denied"


def _ctx_with_password_host(tmp_path, monkeypatch, answers, stored=None):
    from cassa import compat, keyring
    from cassa.connections import Connection
    from cassa.context import AppContext

    reg = ConnectionRegistry()
    transport = _FakeTransport("right")
    spec = HostSpec("pw", "h", "u", auth=AUTH_PASSWORD)
    reg.add(Connection("pw", transport, kind="ssh", protocol="ssh", spec=spec))
    vault = {} if stored is None else {("h", "u", 22): stored}
    monkeypatch.setattr(keyring, "available", lambda: True)
    monkeypatch.setattr(keyring, "lookup", lambda h, u, p: vault.get((h, u, p)))
    monkeypatch.setattr(keyring, "store",
                        lambda h, u, p, pw: vault.__setitem__((h, u, p), pw))
    monkeypatch.setattr(keyring, "forget", lambda h, u, p: vault.pop((h, u, p), None))
    prompts = []

    def dialog(**kw):
        prompts.append(kw.get("error"))
        answer = answers.pop(0) if answers else None
        if answer and answer.endswith("+remember"):
            answer = answer[: -len("+remember")]
            kw["on_store"](answer)
        return answer

    monkeypatch.setattr(compat, "show_ssh_password_dialog", dialog)
    ctx = AppContext(reg, Settings(str(tmp_path / "s.json")))
    return ctx, transport, prompts, vault


def test_login_retries_with_the_reason_and_remembers_on_success(tmp_path, monkeypatch):
    ctx, transport, prompts, vault = _ctx_with_password_host(
        tmp_path, monkeypatch, ["wrong", "right+remember"])
    assert ctx.ensure_ssh_login("pw")
    assert transport.tries == ["wrong", "right"]
    assert prompts == [None, "Login failed: Permission denied"]
    assert vault == {("h", "u", 22): "right"}


def test_a_stale_remembered_password_is_forgotten(tmp_path, monkeypatch):
    ctx, transport, prompts, vault = _ctx_with_password_host(
        tmp_path, monkeypatch, ["right"], stored="old")
    assert ctx.ensure_ssh_login("pw")
    assert transport.tries == ["old", "right"]
    assert vault == {}                  # "Remember" wasn't ticked this time


def test_cancel_blocks_and_key_hosts_pass(tmp_path, monkeypatch):
    ctx, transport, prompts, _vault = _ctx_with_password_host(
        tmp_path, monkeypatch, [])
    assert not ctx.ensure_ssh_login("pw")
    assert transport.tries == []
    assert ctx.ensure_ssh_login("local")
