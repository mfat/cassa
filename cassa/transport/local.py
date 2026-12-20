"""Local transport — runs docker/podman on this machine.

Captured and streamed commands go through ``/bin/sh -lc`` (a login shell so the
user's PATH applies, matching how the CLI behaves in a terminal). In a Flatpak
they run on the host (see :mod:`cassa.hostspawn`). Interactive
commands open a Vte terminal tab. Vte is imported lazily inside
:meth:`spawn_terminal` so the captured path (and the unit tests) don't need a
GTK/Vte runtime.
"""

from __future__ import annotations

import subprocess
from typing import Any, Callable, Optional

from ..hostspawn import host_argv
from ..result import CommandResult
from ..stream import StreamHandle, spawn_stream
from .base import Transport

_SHELL = "/bin/sh"


class LocalTransport(Transport):
    location = "Local machine"

    def run(self, command: str, *, timeout: float = 30,
            input: Optional[str] = None) -> CommandResult:
        try:
            proc = subprocess.run(
                host_argv([_SHELL, "-lc", command]), input=input,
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
        return spawn_stream(host_argv([_SHELL, "-lc", command]), on_line=on_line,
                            on_done=on_done, input=input, dispatch=dispatch)

    def spawn_terminal(self, window: Any, command: str,
                       title: Optional[str] = None, *,
                       pty_prompt: Optional[str] = None,
                       pty_response: Optional[str] = None) -> bool:
        from ..terminal import open_local_terminal  # lazy: pulls in GTK
        return open_local_terminal(window, [_SHELL, "-lc", command], title=title,
                                   pty_prompt=pty_prompt,
                                   pty_response=pty_response)
