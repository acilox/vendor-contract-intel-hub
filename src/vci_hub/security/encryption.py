"""Symmetric encryption for connector credentials."""

from __future__ import annotations

import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from vci_hub.config import Settings, get_settings

_PLACEHOLDER = "__PLACEHOLDER__"


def _derive_fallback_key(seed: str) -> bytes:
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


class CredentialCipher:
    def __init__(self, key: bytes) -> None:
        self._fernet = Fernet(key)

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, token: str) -> str:
        try:
            return self._fernet.decrypt(token.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:  # pragma: no cover - defensive
            raise ValueError("Cannot decrypt value — invalid Fernet token") from exc


@lru_cache(maxsize=1)
def get_cipher(settings: Settings | None = None) -> CredentialCipher:
    s = settings or get_settings()
    raw = s.fernet_key
    if not raw or raw == _PLACEHOLDER:
        key = _derive_fallback_key(s.session_secret or "vci-dev-fallback-seed")
    else:
        key = raw.encode("utf-8") if isinstance(raw, str) else raw
    return CredentialCipher(key)


def encrypt_value(plaintext: str) -> str:
    return get_cipher().encrypt(plaintext)


def decrypt_value(token: str) -> str:
    return get_cipher().decrypt(token)


def mask_secret(value: str | None, *, show: int = 4) -> str:
    if not value:
        return ""
    cleaned = value.strip()
    if len(cleaned) <= show:
        return "*" * len(cleaned)
    return f"{'*' * (len(cleaned) - show)}{cleaned[-show:]}"
