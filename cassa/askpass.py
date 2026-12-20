"""Hand an SSH password to ``ssh`` without a command line or environment.

``ssh`` asks ``$SSH_ASKPASS`` for a password when ``SSH_ASKPASS_REQUIRE=force``
(OpenSSH 8.4+). Ours is a two-line script that reads a named pipe; this
module creates the pipe (mode 0600, in Cassa's private runtime directory)
and writes the password into it once, when the script opens it. The pipe is
gone as soon as the login finishes, read or not.

Both files live in :func:`cassa.hostspawn.runtime_dir`, which the host sees
at the same path, so this works for the host's ssh in a Flatpak too.
"""

from __future__ import annotations

import errno
import os
import secrets
import threading
import time
from typing import Dict, Optional

from .hostspawn import runtime_dir

_SCRIPT = """#!/bin/sh
# Cassa's SSH_ASKPASS: prints the password Cassa writes into the pipe once.
exec cat "$CASSA_ASKPASS_PIPE"
"""


def _script_path() -> str:
    path = os.path.join(runtime_dir(), "askpass.sh")
    try:
        with open(path, encoding="utf-8") as handle:
            current = handle.read()
    except OSError:
        current = None
    if current != _SCRIPT:
        tmp = f"{path}.{secrets.token_hex(4)}"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o700)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(_SCRIPT)
        os.replace(tmp, path)
    return path


class OneTimePassword:
    """``with OneTimePassword(pw) as env: subprocess.run(..., env=...)``.

    ``env`` holds the variables that point ``ssh`` at the helper; the
    password itself is only ever written into the pipe."""

    def __init__(self, password: str) -> None:
        self._data = f"{password}\n".encode()
        self._pipe = os.path.join(runtime_dir(), f"pw-{secrets.token_hex(8)}")
        self._done = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.served = 0

    def __enter__(self) -> Dict[str, str]:
        os.mkfifo(self._pipe, 0o600)
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        return {
            "SSH_ASKPASS": _script_path(),
            "SSH_ASKPASS_REQUIRE": "force",
            "CASSA_ASKPASS_PIPE": self._pipe,
        }

    def __exit__(self, *_exc) -> None:
        self._done.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
        try:
            os.unlink(self._pipe)
        except OSError:
            pass
        self._data = b""

    def _serve(self) -> None:
        """Write the password each time the pipe is opened for reading (ssh
        may ask again after a refusal), until the login is over."""
        while not self._done.is_set():
            try:
                fd = os.open(self._pipe, os.O_WRONLY | os.O_NONBLOCK)
            except OSError as exc:
                if exc.errno in (errno.ENXIO, errno.EAGAIN):  # no reader yet
                    time.sleep(0.05)
                    continue
                return
            try:
                os.set_blocking(fd, True)
                os.write(fd, self._data)
                self.served += 1
            except OSError:
                pass
            finally:
                os.close(fd)
            # Let this reader see end-of-file before a next open.
            time.sleep(0.2)
