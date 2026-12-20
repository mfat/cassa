"""LocalTransport runs captured commands via subprocess (mocked)."""

import subprocess
import types

import pytest

from docker_console.transport.local import LocalTransport
from docker_console.result import CommandResult


def test_run_captures_exit_stdout_stderr(monkeypatch):
    seen = {}

    def fake_run(argv, **kwargs):
        seen["argv"] = argv
        seen["timeout"] = kwargs.get("timeout")
        return types.SimpleNamespace(returncode=0, stdout="out", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    res = LocalTransport().run("docker ps -q", timeout=12)
    assert isinstance(res, CommandResult)
    assert seen["argv"] == ["/bin/sh", "-lc", "docker ps -q"]
    assert seen["timeout"] == 12
    assert res.exit_code == 0 and res.stdout == "out" and res.ok


def test_run_nonzero(monkeypatch):
    monkeypatch.setattr(subprocess, "run",
                        lambda *a, **k: types.SimpleNamespace(
                            returncode=1, stdout="", stderr="boom"))
    res = LocalTransport().run("docker bogus")
    assert res.exit_code == 1 and res.stderr == "boom" and not res.ok


def test_run_timeout(monkeypatch):
    def fake_run(*a, **k):
        raise subprocess.TimeoutExpired(cmd="x", timeout=1)

    monkeypatch.setattr(subprocess, "run", fake_run)
    res = LocalTransport().run("docker ps", timeout=1)
    assert res.exit_code == -1 and "timed out" in res.stderr.lower()


def test_run_oserror(monkeypatch):
    def fake_run(*a, **k):
        raise OSError("no /bin/sh")

    monkeypatch.setattr(subprocess, "run", fake_run)
    res = LocalTransport().run("docker ps")
    assert res.exit_code == -1 and "no /bin/sh" in res.stderr


def test_local_stream_delivers_lines_and_exit_code():
    import threading

    from docker_console.transport.local import LocalTransport

    lines, codes, done = [], [], threading.Event()

    def dispatch(fn, *args):
        fn(*args)

    def on_done(code):
        codes.append(code)
        done.set()

    handle = LocalTransport().stream(
        "cat; echo err >&2; exit 3", on_line=lines.append, on_done=on_done,
        input="a\nb\n", dispatch=dispatch)
    assert done.wait(5)
    assert lines == ["a", "b", "err"]
    assert codes == [3]
    handle.stop()  # stopping a finished stream is harmless
    assert not handle.running


def test_local_run_passes_stdin():
    from docker_console.transport.local import LocalTransport

    res = LocalTransport().run("cat", input="pw\n")
    assert (res.exit_code, res.stdout) == (0, "pw\n")


def test_ssh_argv_shares_a_connection_and_never_prompts():
    from docker_console.transport.ssh import SSHTransport

    t = SSHTransport("web.example", user="deploy", port=2222, key_file="/k")
    argv = t.command_argv("docker ps")
    assert argv[0] == "ssh" and argv[-3:] == ["--", "web.example", "docker ps"]
    joined = " ".join(argv)
    for opt in ("ControlMaster=auto", "BatchMode=yes",
                "StrictHostKeyChecking=accept-new", "-p 2222", "-l deploy",
                "-i /k"):
        assert opt in joined
    # Terminals get a TTY and may prompt (password / passphrase).
    tty = " ".join(t.command_argv("sh", batch=False, tty=True))
    assert "-t" in tty.split() and "BatchMode" not in tty


def test_ssh_defaults_omit_port_and_user():
    from docker_console.transport.ssh import SSHTransport

    argv = SSHTransport("h").command_argv("true")
    assert "-p" not in argv and "-l" not in argv and "-i" not in argv
