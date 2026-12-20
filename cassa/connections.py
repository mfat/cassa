"""Connection registry — the docker targets the app can manage.

Always holds the ``local`` connection (:class:`LocalTransport`), plus the SSH
hosts the user added (:class:`SSHTransport`). Added hosts are saved in the
settings under ``hosts`` as a list of ``{name, host, user, port, key_file,
auth}``; ``auth`` is ``"key"`` (key or agent) or ``"password"``. Passwords
are never saved there (see :mod:`cassa.keyring`).

The UI reads ``.nickname`` (identifier, also the settings key), ``.protocol``
(``"ssh"`` hosts are listed after Local) and ``.display_name``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .transport.base import Transport
from .transport.local import LocalTransport
from .transport.ssh import SSHTransport

LOCAL_NICKNAME = "local"
_HOSTS_KEY = "hosts"
AUTH_KEY = "key"
AUTH_PASSWORD = "password"


@dataclass
class HostSpec:
    """What the user typed in the Add host form."""

    name: str
    host: str
    user: str = ""
    port: int = 22
    key_file: str = ""
    auth: str = AUTH_KEY

    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "host": self.host, "user": self.user,
                "port": int(self.port), "key_file": self.key_file,
                "auth": self.auth}

    @property
    def password_auth(self) -> bool:
        return self.auth == AUTH_PASSWORD

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Optional["HostSpec"]:
        try:
            name = str(data.get("name") or "").strip()
            host = str(data.get("host") or "").strip()
            if not name or not host:
                return None
            auth = data.get("auth")
            return cls(name, host, str(data.get("user") or ""),
                       int(data.get("port") or 22),
                       str(data.get("key_file") or ""),
                       AUTH_PASSWORD if auth == AUTH_PASSWORD else AUTH_KEY)
        except (AttributeError, TypeError, ValueError):
            return None

    @property
    def destination(self) -> str:
        dest = f"{self.user}@{self.host}" if self.user else self.host
        return dest if self.port == 22 else f"{dest}:{self.port}"


@dataclass
class Connection:
    nickname: str
    transport: Transport
    kind: str = "local"          # "local" | "ssh"
    protocol: str = "local"      # mirrors sshpilot's connection attr the UI reads
    label: str = ""
    spec: Optional[HostSpec] = None

    def __post_init__(self) -> None:
        if not self.label:
            self.label = "Local Docker" if self.kind == "local" else self.nickname

    @property
    def display_name(self) -> str:
        return "Local" if self.kind == "local" else self.nickname


def _forget_password(spec: HostSpec) -> None:
    from . import keyring

    keyring.forget(spec.host, spec.user, spec.port)


def _ssh_connection(spec: HostSpec) -> Connection:
    transport = SSHTransport(spec.host, user=spec.user, port=spec.port,
                             key_file=spec.key_file,
                             password_auth=spec.password_auth)
    return Connection(spec.name, transport, kind="ssh", protocol="ssh",
                      spec=spec)


class ConnectionRegistry:
    """Ordered set of connections keyed by nickname: local first, then the
    saved SSH hosts. ``settings`` (optional) persists the SSH hosts."""

    def __init__(self, settings: Any = None) -> None:
        self._settings = settings
        self._by_nick: Dict[str, Connection] = {}
        self.add(Connection(LOCAL_NICKNAME, LocalTransport(), kind="local"))
        for raw in (settings.get(_HOSTS_KEY, []) if settings else []) or []:
            spec = HostSpec.from_dict(raw) if isinstance(raw, dict) else None
            if spec is not None and spec.name not in self._by_nick:
                self.add(_ssh_connection(spec))

    def add(self, conn: Connection) -> None:
        self._by_nick[conn.nickname] = conn

    def get(self, nickname: str) -> Optional[Connection]:
        return self._by_nick.get(nickname)

    def transport_for(self, nickname: str) -> Optional[Transport]:
        conn = self._by_nick.get(nickname)
        return conn.transport if conn else None

    def all(self) -> List[Connection]:
        return list(self._by_nick.values())

    # -- saved SSH hosts --------------------------------------------------
    def name_taken(self, name: str, *, ignore: Optional[str] = None) -> bool:
        return name != ignore and (name in self._by_nick
                                   or name.lower() == LOCAL_NICKNAME)

    def save_host(self, spec: HostSpec, *, replacing: Optional[str] = None) -> Connection:
        """Add ``spec``, or replace the host called ``replacing`` with it
        (keeping its place in the list). Returns the new connection."""
        if not spec.name or not spec.host:
            raise ValueError("a host needs a name and an address")
        if self.name_taken(spec.name, ignore=replacing):
            raise ValueError(f"a host named {spec.name!r} already exists")
        conn = _ssh_connection(spec)
        items = list(self._by_nick.items())
        if replacing in self._by_nick:
            old = self._by_nick[replacing].spec
            if old is not None and old.password_auth and (
                    not spec.password_auth
                    or (old.host, old.user, old.port) != (spec.host, spec.user, spec.port)):
                _forget_password(old)
            self._close(replacing)
            items = [(spec.name, conn) if nick == replacing else (nick, c)
                     for nick, c in items]
        else:
            items.append((spec.name, conn))
        self._by_nick = dict(items)
        self._persist()
        return conn

    def remove_host(self, nickname: str) -> bool:
        conn = self._by_nick.get(nickname)
        if conn is None or conn.kind != "ssh":
            return False
        self._close(nickname)
        if conn.spec is not None and conn.spec.password_auth:
            _forget_password(conn.spec)
        del self._by_nick[nickname]
        self._persist()
        return True

    def _close(self, nickname: str) -> None:
        close = getattr(self._by_nick[nickname].transport, "close", None)
        if callable(close):
            close()

    def _persist(self) -> None:
        if self._settings is not None:
            self._settings.set(_HOSTS_KEY, [
                c.spec.to_dict() for c in self._by_nick.values()
                if c.kind == "ssh" and c.spec is not None])
