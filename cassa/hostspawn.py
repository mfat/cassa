"""Run commands on the host when Cassa is inside a Flatpak sandbox.

The sandbox has no ``docker``, ``podman`` or ``ssh``, and couldn't reach the
daemon socket or the user's SSH keys and agent anyway. So in a Flatpak every
command goes through ``flatpak-spawn --host`` (needs
``--talk-name=org.freedesktop.Flatpak``) and runs as the user, on the host,
exactly as it would outside the sandbox. Outside a Flatpak nothing changes.
"""

from __future__ import annotations

import os
from typing import List


def in_flatpak() -> bool:
    return os.path.exists("/.flatpak-info")


def host_argv(argv: List[str], *, terminal: bool = False) -> List[str]:
    """``argv`` as it must be spawned to run on the host.

    ``--watch-bus`` ends the host process when we go away (a timed-out or
    stopped command must not linger). Terminals get a ``TERM``, which
    ``flatpak-spawn`` doesn't forward."""
    if not in_flatpak():
        return list(argv)
    prefix = ["flatpak-spawn", "--host", "--watch-bus"]
    if terminal:
        prefix.append(f"--env=TERM={os.environ.get('TERM') or 'xterm-256color'}")
    return prefix + list(argv)


def runtime_dir() -> str:
    """A private directory the host sees at the same path (for ssh's
    ControlMaster sockets). In a Flatpak only ``$XDG_RUNTIME_DIR/app/<id>`` is
    shared with the host; elsewhere ``$XDG_RUNTIME_DIR/cassa``."""
    base = os.environ.get("XDG_RUNTIME_DIR") or os.path.join(
        os.path.expanduser("~"), ".cache")
    app_id = os.environ.get("FLATPAK_ID")
    path = (os.path.join(base, "app", app_id) if in_flatpak() and app_id
            else os.path.join(base, "cassa"))
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path
