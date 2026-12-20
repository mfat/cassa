"""SSH transport — runs docker/podman on a remote host through the ``ssh`` client.

Captured and streamed commands run non-interactively (``BatchMode``) and all
share one connection per host (``ControlMaster``), which keeps the frequent
refreshes cheap. Interactive commands open ``ssh -t`` in a terminal tab.

A host logs in with a key or the agent, or — ``password_auth`` — with a
password: :meth:`SSHTransport.login` then opens the shared connection itself,
handing the password over through :mod:`cassa.askpass`, and keeps it open
until Cassa closes it, so every later command, terminal and port forward
rides on it without asking again.

A new host key is accepted and remembered on first use
(``StrictHostKeyChecking=accept-new``); a *changed* key is still refused.

In a Flatpak, ``ssh`` is the host's (see :mod:`cassa.hostspawn`), so the
user's keys, agent, ``known_hosts`` and config apply as usual.
"""

from __future__ import annotations

import atexit
import os
import socket
import subprocess
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from ..askpass import OneTimePassword
from ..hostspawn import host_argv, host_env, runtime_dir
from ..result import CommandResult
from ..stream import StreamHandle, spawn_stream
from .base import Transport


def _control_dir() -> str:
    return runtime_dir()


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


class SSHTransport(Transport):
    location = "Remote host (SSH)"

    def __init__(self, host: str, *, user: str = "", port: int = 22,
                 key_file: str = "", password_auth: bool = False) -> None:
        if not host:
            raise ValueError("an SSH host address is required")
        self.host = host
        self.user = user
        self.port = int(port or 22)
        self.key_file = key_file
        self.password_auth = password_auth
        # remote port -> (local port, Popen of a standalone forward, or None
        # for one added to the shared connection)
        self._forwards: Dict[int, tuple] = {}
        self._lock = threading.Lock()
        atexit.register(self.close)

    # -- argv -------------------------------------------------------------
    def _base_argv(self, *, batch: bool, shared: bool = True,
                   master: str = "auto") -> List[str]:
        # ssh keeps the first value it sees for an option, so these come first.
        if shared:
            argv = [
                "ssh",
                "-o", f"ControlMaster={master}",
                "-o", f"ControlPath={os.path.join(_control_dir(), 'cm-%C')}",
                # A password login is kept until Cassa closes it; a key login
                # is cheap to redo, so its connection goes after a minute idle.
                "-o", f"ControlPersist={'yes' if self.password_auth else '60'}",
            ]
        else:
            argv = ["ssh", "-o", "ControlMaster=no", "-o", "ControlPath=none"]
        argv += [
            "-o", "ConnectTimeout=10",
            "-o", "ServerAliveInterval=15",
            "-o", "StrictHostKeyChecking=accept-new",
        ]
        if batch:
            argv += ["-o", "BatchMode=yes"]
        if self.port != 22:
            argv += ["-p", str(self.port)]
        if self.user:
            argv += ["-l", self.user]
        if self.key_file:
            argv += ["-i", os.path.expanduser(self.key_file)]
        return argv

    def command_argv(self, command: str, *, batch: bool = True,
                     tty: bool = False, on_host: bool = True) -> List[str]:
        """The ``ssh`` argv for ``command``; ``on_host`` wraps it to run on
        the host in a Flatpak (terminals do that themselves)."""
        argv = self._base_argv(batch=batch)
        if tty:
            # LogLevel=ERROR drops "Shared connection to … closed." at exit.
            argv += ["-t", "-o", "LogLevel=ERROR"]
        argv += ["--", self.host, command]
        return host_argv(argv) if on_host else argv

    # -- Transport --------------------------------------------------------
    def run(self, command: str, *, timeout: float = 30,
            input: Optional[str] = None) -> CommandResult:
        try:
            proc = subprocess.run(
                self.command_argv(command), input=input,
                stdin=None if input is not None else subprocess.DEVNULL,
                capture_output=True, text=True, timeout=timeout, check=False,
            )
            return CommandResult(proc.returncode, proc.stdout, proc.stderr)
        except subprocess.TimeoutExpired:
            return CommandResult(-1, "", "Command timed out")
        except OSError as exc:
            return CommandResult(-1, "", str(exc))

    def stream(self, command: str, *,
               on_line: Callable[[str], None],
               on_done: Optional[Callable[[int], None]] = None,
               input: Optional[str] = None,
               dispatch: Callable[..., None]) -> StreamHandle:
        return spawn_stream(self.command_argv(command), on_line=on_line,
                            on_done=on_done, input=input, dispatch=dispatch)

    def spawn_terminal(self, window: Any, command: str,
                       title: Optional[str] = None, *,
                       pty_prompt: Optional[str] = None,
                       pty_response: Optional[str] = None) -> bool:
        from ..terminal import open_local_terminal  # lazy: pulls in GTK
        return open_local_terminal(
            window, self.command_argv(command, batch=False, tty=True,
                                      on_host=False),
            title=title, pty_prompt=pty_prompt, pty_response=pty_response)

    # -- the shared connection ---------------------------------------------
    def _control(self, operation: str, *extra: str,
                 timeout: float = 10) -> subprocess.CompletedProcess:
        """``ssh -O <operation>`` on this host's shared connection."""
        argv = self._base_argv(batch=True) + ["-O", operation, *extra,
                                              "--", self.host]
        return subprocess.run(host_argv(argv), stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=timeout,
                              check=False)

    def connected(self) -> bool:
        """Whether the shared connection is up."""
        try:
            return self._control("check", timeout=5).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def login(self, password: str, *, timeout: float = 30) -> Optional[str]:
        """Open the shared connection, logging in with ``password``. Returns
        ``None`` on success, else ssh's reason. Blocking."""
        argv = self._base_argv(batch=False, master="yes") + [
            "-o", "NumberOfPasswordPrompts=1",
            "-o", "PreferredAuthentications=keyboard-interactive,password",
            # -f: background once logged in, so the exit status is the answer.
            "-N", "-f", "--", self.host,
        ]
        with OneTimePassword(password) as env:
            try:
                proc = subprocess.run(
                    host_argv(argv, env=env, watch=False), env=host_env(env),
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE, text=True, timeout=timeout,
                    check=False)
            except subprocess.TimeoutExpired:
                return "timed out"
            except OSError as exc:
                return str(exc)
        if proc.returncode == 0:
            return None
        lines = [line.strip() for line in (proc.stderr or "").splitlines()
                 if line.strip()]
        return lines[-1] if lines else f"ssh exited with status {proc.returncode}"

    def disconnect(self) -> None:
        """Close the shared connection (and so its port forwards)."""
        try:
            self._control("exit", timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass

    # -- port forwards ----------------------------------------------------
    def forward(self, remote_port: int, *, timeout: float = 15) -> int:
        """A local port forwarded to ``localhost:remote_port`` on the host.
        Added to the shared connection when it is up (a password host needs
        that: a new connection would have to log in again), otherwise run as
        its own ``ssh``. Blocking; raises ``RuntimeError`` if it doesn't come
        up."""
        remote_port = int(remote_port)
        with self._lock:
            known = self._forwards.get(remote_port)
            if known and (known[1] is None and _port_open(known[0])
                          or known[1] is not None and known[1].poll() is None):
                return known[0]
            local = _free_port()
            spec = f"127.0.0.1:{local}:localhost:{remote_port}"
            if self.connected():
                done = self._control("forward", "-L", spec)
                if done.returncode != 0:
                    raise RuntimeError((done.stderr or "").strip()
                                       or "ssh refused the forward")
                self._forwards[remote_port] = (local, None)
                return local
            if self.password_auth:
                raise RuntimeError("not connected — refresh to log in again")
            # Its own connection: as a shared master, ssh would fork into the
            # background (ControlPersist) and the process here would exit.
            argv = self._base_argv(batch=True, shared=False) + [
                "-N", "-o", "ExitOnForwardFailure=yes",
                "-L", f"127.0.0.1:{local}:localhost:{remote_port}",
                "--", self.host,
            ]
            argv = host_argv(argv)
            try:
                proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.DEVNULL,
                                        stderr=subprocess.PIPE, text=True)
            except OSError as exc:
                raise RuntimeError(str(exc)) from exc
            self._forwards[remote_port] = (local, proc)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                err = (proc.stderr.read() if proc.stderr else "").strip()
                raise RuntimeError(err or "ssh exited")
            if _port_open(local):
                return local
            time.sleep(0.2)
        proc.terminate()
        raise RuntimeError("timed out waiting for the forward")

    def close(self) -> None:
        """Stop this host's port forwards; a password host's connection too
        (it would otherwise stay open after Cassa quits)."""
        with self._lock:
            forwards, self._forwards = list(self._forwards.values()), {}
        for _local, proc in forwards:
            if proc is not None and proc.poll() is None:
                proc.terminate()
        if self.password_auth:
            self.disconnect()
