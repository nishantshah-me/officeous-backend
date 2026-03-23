import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings

_ENCRYPTED_PREFIX = "enc::"
_HASHED_PREFIX = "$pbkdf2-sha256$"


def _build_fernet() -> Fernet:
    secret = (settings.SECRET_KEY or "").encode("utf-8")
    if not secret:
        raise ValueError("SECRET_KEY is required to encrypt/decrypt SMTP passwords")
    key = base64.urlsafe_b64encode(hashlib.sha256(secret).digest())
    return Fernet(key)


def encrypt_secret(value: str) -> str:
    if not value:
        return value
    token = _build_fernet().encrypt(value.encode("utf-8")).decode("utf-8")
    return f"{_ENCRYPTED_PREFIX}{token}"


def decrypt_secret(value: str | None) -> str | None:
    if not value:
        return None
    if is_hashed_secret(value):
        return None
    if not is_encrypted_secret(value):
        # Backward compatibility for legacy plain text values
        return value

    token = value[len(_ENCRYPTED_PREFIX):]
    try:
        return _build_fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None


def is_encrypted_secret(value: str | None) -> bool:
    return bool(value and value.startswith(_ENCRYPTED_PREFIX))


def is_hashed_secret(value: str | None) -> bool:
    return bool(value and value.startswith(_HASHED_PREFIX))
