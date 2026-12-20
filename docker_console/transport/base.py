"""Transport abstraction — the seam between the UI and *where* docker runs.

A transport knows how to run a captured command, stream a long-lived one line
by line, and open an interactive terminal for one. The local transport runs on
this machine; a future SSH transport runs on a remote host over the same
interface (see ``ssh.py``). The UI and :class:`docker_console.client.DockerClient`
never care which one they're talking to.
"""

from __future__ import annotations

import abc
from typing import Any, Callable, Optional

from ..result import CommandResult
from ..stream import StreamHandle


class Transport(abc.ABC):
    """Runs docker/podman commands somewhere (local machine, remote host, …)."""

    #: Short, human-facing description of where this runs (e.g. "Local machine").
    location: str = ""

    @abc.abstractmethod
    def run(self, command: str, *, timeout: float = 30,
            input: Optional[str] = None) -> CommandResult:
        """Run a captured shell command and return its result. ``input`` is
        written to its stdin (e.g. a password for ``sudo -S``). Never raises
        for a non-zero exit — that's encoded in :attr:`CommandResult.exit_code`."""

    @abc.abstractmethod
    def stream(self, command: str, *,
               on_line: Callable[[str], None],
               on_done: Optional[Callable[[int], None]] = None,
               input: Optional[str] = None,
               dispatch: Callable[..., None]) -> StreamHandle:
        """Start a long-lived command; deliver each stdout/stderr line to
        ``on_line`` and the exit code to ``on_done``, both through
        ``dispatch`` (which runs them on the UI thread). No timeout: the
        caller stops the returned handle."""

    @abc.abstractmethod
    def spawn_terminal(self, window: Any, command: str,
                       title: Optional[str] = None, *,
                       pty_prompt: Optional[str] = None,
                       pty_response: Optional[str] = None) -> bool:
        """Open an interactive terminal tab in ``window`` running ``command``.
        ``pty_prompt``/``pty_response`` arm a one-shot auto-fill: the first
        time the prompt appears, the response (plus newline) is typed in.
        Returns True if the terminal was opened."""

    # ControlMaster-style connection reuse is an SSH concept; local is a no-op.
    def acquire_multiplex(self) -> None:  # noqa: D401
        pass

    def release_multiplex(self) -> None:
        pass
