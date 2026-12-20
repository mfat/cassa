"""Commands go through flatpak-spawn --host only inside a Flatpak."""

from cassa import hostspawn
from cassa.transport.ssh import SSHTransport


def test_outside_flatpak_argv_is_unchanged(monkeypatch):
    monkeypatch.setattr(hostspawn, "in_flatpak", lambda: False)
    assert hostspawn.host_argv(["sh", "-lc", "docker ps"]) == ["sh", "-lc", "docker ps"]


def test_inside_flatpak_commands_run_on_the_host(monkeypatch):
    monkeypatch.setattr(hostspawn, "in_flatpak", lambda: True)
    monkeypatch.delenv("TERM", raising=False)
    assert hostspawn.host_argv(["sh", "-lc", "x"]) == [
        "flatpak-spawn", "--host", "--watch-bus", "sh", "-lc", "x"]
    assert hostspawn.host_argv(["sh"], terminal=True) == [
        "flatpak-spawn", "--host", "--watch-bus",
        "--env=TERM=xterm-256color", "sh"]


def test_ssh_control_sockets_use_the_shared_app_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(hostspawn, "in_flatpak", lambda: True)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("FLATPAK_ID", "io.github.mfat.Cassa")
    argv = SSHTransport("h").command_argv("docker ps")
    assert argv[:3] == ["flatpak-spawn", "--host", "--watch-bus"]
    control = next(a for a in argv if a.startswith("ControlPath="))
    assert control.startswith(
        f"ControlPath={tmp_path}/app/io.github.mfat.Cassa/")
