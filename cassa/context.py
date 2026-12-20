"""AppContext — the shim the Docker Console page/tabs were written against.

The UI was extracted from an sshpilot plugin where a ``PluginContext`` provided
captured, streamed and terminal commands (local and per connection),
``settings``, ``list_connections``, ``run_on_ui_thread`` and ``ui.notify``. This
object reproduces the part of that surface the page uses, backed by the
connection registry + transports and the app window — so ``page.py`` and the
tab mixins run (nearly) unchanged. sshpilot's daemon (stored SSH passwords)
reports itself unavailable.
"""

from __future__ import annotations

import logging
import threading
from gettext import gettext as _
from typing import Any, Callable, List, Optional

from gi.repository import GLib

from .connections import LOCAL_NICKNAME, ConnectionRegistry
from .result import CommandResult
from .settings import Settings
from .stream import StreamHandle

logger = logging.getLogger(__name__)


def _wait(fn: Callable[[], Any]) -> Any:
    """Run ``fn`` on a worker thread and return its result, spinning a
    nested main loop meanwhile so the UI keeps drawing."""
    out: dict = {}
    loop = GLib.MainLoop()

    def worker() -> None:
        try:
            out["value"] = fn()
        except Exception as exc:  # noqa: BLE001 — reported as a failure
            out["value"] = None
            logger.debug("background call failed", exc_info=True)
            out["error"] = exc
        GLib.idle_add(lambda: (loop.quit(), False)[1])

    threading.Thread(target=worker, daemon=True).start()
    loop.run()
    if "error" in out:
        raise out["error"]
    return out.get("value")


class _UiFacade:
    """``ctx.ui`` — the bits the page touches."""

    def __init__(self, window: Any) -> None:
        self._window = window

    def notify(self, message: str, *_a, **_k) -> None:
        if self._window is not None:
            self._window.toast(message)


class AppContext:
    def __init__(self, registry: ConnectionRegistry, settings: Settings,
                 window: Any = None) -> None:
        self._registry = registry
        self.settings = settings
        self._window = window
        self.ui = _UiFacade(window)

    def bind_window(self, window: Any) -> None:
        self._window = window
        self.ui = _UiFacade(window)

    # -- captured commands ------------------------------------------------
    def run_command(self, nickname: str, command: str, *,
                    timeout: float = 30,
                    input: Optional[str] = None) -> CommandResult:
        transport = self._registry.transport_for(nickname)
        if transport is None:
            return CommandResult(-1, "", f"No connection named {nickname!r}")
        return transport.run(command, timeout=timeout, input=input)

    def run_local_command(self, command: str, *, timeout: float = 30,
                          input: Optional[str] = None) -> CommandResult:
        return self.run_command(LOCAL_NICKNAME, command, timeout=timeout,
                                input=input)

    # -- streamed commands ------------------------------------------------
    def run_command_stream(self, nickname: str, command: str, *,
                           on_line: Callable[[str], None],
                           on_done: Optional[Callable[[int], None]] = None,
                           input: Optional[str] = None) -> StreamHandle:
        transport = self._registry.transport_for(nickname)
        if transport is None:
            handle = StreamHandle()
            handle.stop()
            if on_done is not None:
                self.run_on_ui_thread(on_done, -1)
            return handle
        return transport.stream(command, on_line=on_line, on_done=on_done,
                                input=input, dispatch=self.run_on_ui_thread)

    def run_local_command_stream(self, command: str, *,
                                 on_line: Callable[[str], None],
                                 on_done: Optional[Callable[[int], None]] = None,
                                 input: Optional[str] = None) -> StreamHandle:
        return self.run_command_stream(LOCAL_NICKNAME, command, on_line=on_line,
                                       on_done=on_done, input=input)

    # -- interactive commands ---------------------------------------------
    def open_command_terminal(self, nickname: str, command: str,
                              title: Optional[str] = None, *,
                              pty_prompt: Optional[str] = None,
                              pty_response: Optional[str] = None) -> bool:
        transport = self._registry.transport_for(nickname)
        if transport is None or self._window is None:
            return False
        try:
            return bool(transport.spawn_terminal(
                self._window, command, title=title,
                pty_prompt=pty_prompt, pty_response=pty_response))
        except Exception:  # noqa: BLE001 — surface as a failed open
            logger.debug("open_command_terminal failed", exc_info=True)
            return False

    def open_local_command_terminal(self, command: str, *,
                                    title: Optional[str] = None,
                                    pty_prompt: Optional[str] = None,
                                    pty_response: Optional[str] = None) -> bool:
        return self.open_command_terminal(LOCAL_NICKNAME, command, title=title,
                                          pty_prompt=pty_prompt,
                                          pty_response=pty_response)

    # -- sshpilot-only services -------------------------------------------
    def daemon_client(self) -> None:
        """sshpilot's daemon (stored SSH passwords) doesn't exist here: SSH
        hosts log in with a key or the agent."""
        return None

    def ensure_local_forward(self, nickname: str, remote_port: int, *,
                             timeout: float = 15) -> int:
        """A local port forwarded to ``remote_port`` on an SSH host.
        Blocking; raises ``RuntimeError`` on failure."""
        forward = getattr(self._registry.transport_for(nickname), "forward", None)
        if not callable(forward):
            raise RuntimeError(f"{nickname!r} is not an SSH host")
        return forward(remote_port, timeout=timeout)

    # -- SSH password login -------------------------------------------------
    def ensure_ssh_login(self, nickname: str, widget: Any = None) -> bool:
        """Make sure a password host's shared connection is up, asking for
        the password (or taking the remembered one) when it isn't. True for
        a key/agent host. GTK thread only: it may show a dialog, and waits
        for ssh in a nested main loop so the window stays responsive."""
        conn = self._registry.get(nickname)
        spec = getattr(conn, "spec", None)
        transport = getattr(conn, "transport", None)
        if spec is None or not spec.password_auth or transport is None:
            return True
        try:
            if _wait(transport.connected):
                return True
        except Exception:  # noqa: BLE001 — treat as not connected
            pass

        from . import keyring
        from .compat import show_ssh_password_dialog

        password = keyring.lookup(spec.host, spec.user, spec.port)
        from_keyring = password is not None
        error: Optional[str] = None
        for _attempt in range(3):
            remember = {"yes": False}
            if password is None:
                password = show_ssh_password_dialog(
                    from_widget=widget,
                    heading=_("SSH password for “{name}”").format(name=nickname),
                    body=_("Log in to {dest} to manage its containers.").format(
                        dest=spec.destination),
                    error=error,
                    allow_store=keyring.available(),
                    on_store=lambda _pw: remember.update(yes=True),
                )
                if not password:
                    return False
            try:
                problem = _wait(lambda pw=password: transport.login(pw))
            except Exception as exc:  # noqa: BLE001 — a failed attempt
                problem = str(exc) or type(exc).__name__
            if problem is None:
                if remember["yes"]:
                    keyring.store(spec.host, spec.user, spec.port, password)
                return True
            logger.info("SSH login to %s failed: %s", nickname, problem)
            if from_keyring:
                # The remembered password no longer works: forget it.
                keyring.forget(spec.host, spec.user, spec.port)
                from_keyring = False
            error = _("Login failed: {reason}").format(reason=problem)
            password = None
        return False

    @property
    def registry(self) -> ConnectionRegistry:
        return self._registry

    # -- connections ------------------------------------------------------
    def list_connections(self) -> List[Any]:
        return self._registry.all()

    # -- threading --------------------------------------------------------
    def run_on_ui_thread(self, fn: Callable[..., Any], *args: Any) -> None:
        GLib.idle_add(lambda: (fn(*args), False)[1])

    # -- SSH connection reuse (no-op locally; SSH transport adds it later) -
    def acquire_multiplex(self, nickname: str) -> None:
        t = self._registry.transport_for(nickname)
        if t is not None:
            t.acquire_multiplex()

    def release_multiplex(self, nickname: str) -> None:
        t = self._registry.transport_for(nickname)
        if t is not None:
            t.release_multiplex()
