"""SSH transport — runs docker/podman on a remote host through the ``ssh`` client.

Captured and streamed commands run non-interactively (``BatchMode``), so the
host must accept a key or the SSH agent; a password prompt would hang. All of
them share one connection per host (``ControlMaster``), which keeps the
frequent refreshes cheap. Interactive commands open ``ssh -t`` in a terminal
tab, where a password or passphrase can still be typed.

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

from ..hostspawn import host_argv, runtime_dir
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
                 key_file: str = "") -> None:
        if not host:
            raise ValueError("an SSH host address is required")
        self.host = host
        self.user = user
        self.port = int(port or 22)
        self.key_file = key_file
        self._forwards: Dict[int, tuple] = {}  # remote port -> (local, Popen)
        self._lock = threading.Lock()
        atexit.register(self.close)

    # -- argv -------------------------------------------------------------
    def _base_argv(self, *, batch: bool, shared: bool = True) -> List[str]:
        if shared:
            argv = [
                "ssh",
                "-o", "ControlMaster=auto",
                "-o", f"ControlPath={os.path.join(_control_dir(), 'cm-%C')}",
                "-o", "ControlPersist=60",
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

    # -- port forwards ----------------------------------------------------
    def forward(self, remote_port: int, *, timeout: float = 15) -> int:
        """A local port forwarded to ``localhost:remote_port`` on the host,
        reused while its ``ssh`` process lives. Blocking; raises
        ``RuntimeError`` if the forward does not come up."""
        remote_port = int(remote_port)
        with self._lock:
            known = self._forwards.get(remote_port)
            if known and known[1].poll() is None:
                return known[0]
            local = _free_port()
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
        """Stop this host's port forwards."""
        with self._lock:
            forwards, self._forwards = list(self._forwards.values()), {}
        for _local, proc in forwards:
            if proc.poll() is None:
                proc.terminate()
