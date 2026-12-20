"""Run commands on the host when Cassa is inside a Flatpak sandbox.

The sandbox has no ``docker``, ``podman`` or ``ssh``, and couldn't reach the
daemon socket or the user's SSH keys and agent anyway. So in a Flatpak every
command goes through ``flatpak-spawn --host`` (needs
``--talk-name=org.freedesktop.Flatpak``) and runs as the user, on the host,
exactly as it would outside the sandbox. Outside a Flatpak nothing changes.
"""

from __future__ import annotations

import os
from typing import Dict, List, Optional


def in_flatpak() -> bool:
    return os.path.exists("/.flatpak-info")


def host_argv(argv: List[str], *, terminal: bool = False,
              env: Optional[Dict[str, str]] = None,
              watch: bool = True) -> List[str]:
    """``argv`` as it must be spawned to run on the host.

    ``--watch-bus`` ends the host process when we go away (a timed-out or
    stopped command must not linger); ``watch=False`` leaves it out for a
    process meant to outlive us. Terminals get a ``TERM``, which
    ``flatpak-spawn`` doesn't forward. ``env`` is extra environment for the
    host process: pass the same dict to :func:`host_env` for the local
    ``subprocess`` call, which covers running outside a Flatpak."""
    if not in_flatpak():
        return list(argv)
    prefix = ["flatpak-spawn", "--host"]
    if watch:
        prefix.append("--watch-bus")
    if terminal:
        prefix.append(f"--env=TERM={os.environ.get('TERM') or 'xterm-256color'}")
    prefix += [f"--env={key}={value}" for key, value in (env or {}).items()]
    return prefix + list(argv)


def host_env(env: Optional[Dict[str, str]] = None) -> Optional[Dict[str, str]]:
    """The ``env=`` for ``subprocess`` to go with :func:`host_argv`: outside a
    Flatpak, ours plus ``env``; inside, ``None`` (flatpak-spawn got ``env``
    as ``--env`` options and the host process starts from the host's)."""
    if not env or in_flatpak():
        return None
    return {**os.environ, **env}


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
