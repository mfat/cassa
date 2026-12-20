"""SSH passwords in the system keyring (libsecret), when the user asks.

Stored per host as ``user@host:port`` so a renamed host in the list keeps
its password. In a Flatpak, libsecret goes through the Secret portal by
itself. Without libsecret nothing is stored and lookups find nothing.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

_SCHEMA_NAME = "io.github.mfat.Cassa.SSHPassword"
_secret: Any = None
_schema: Any = None


def _load() -> Any:
    global _secret, _schema
    if _secret is None:
        try:
            import gi

            gi.require_version("Secret", "1")
            from gi.repository import Secret

            _schema = Secret.Schema.new(
                _SCHEMA_NAME, Secret.SchemaFlags.NONE,
                {"host": Secret.SchemaAttributeType.STRING,
                 "user": Secret.SchemaAttributeType.STRING,
                 "port": Secret.SchemaAttributeType.STRING})
            _secret = Secret
        except (ImportError, ValueError):
            logger.debug("libsecret unavailable: passwords are not stored")
            _secret = False
    return _secret or None


def available() -> bool:
    return _load() is not None


def _attributes(host: str, user: str, port: int) -> dict:
    return {"host": host, "user": user or "", "port": str(int(port or 22))}


def lookup(host: str, user: str, port: int) -> Optional[str]:
    secret = _load()
    if secret is None:
        return None
    try:
        return secret.password_lookup_sync(
            _schema, _attributes(host, user, port), None)
    except Exception:  # noqa: BLE001 — keyring locked, no service, …
        logger.debug("keyring lookup failed", exc_info=True)
        return None


def store(host: str, user: str, port: int, password: str) -> bool:
    secret = _load()
    if secret is None:
        return False
    label = f"Cassa SSH password for {user + '@' if user else ''}{host}"
    try:
        return bool(secret.password_store_sync(
            _schema, _attributes(host, user, port), secret.COLLECTION_DEFAULT,
            label, password, None))
    except Exception:  # noqa: BLE001
        logger.warning("could not store the SSH password", exc_info=True)
        return False


def forget(host: str, user: str, port: int) -> None:
    secret = _load()
    if secret is None:
        return
    try:
        secret.password_clear_sync(_schema, _attributes(host, user, port), None)
    except Exception:  # noqa: BLE001
        logger.debug("keyring clear failed", exc_info=True)
