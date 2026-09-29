from hashlib import sha256
import secrets
from datetime import timedelta

from pwdlib import PasswordHash


_password_hash = PasswordHash.recommended()
SESSION_DURATION = timedelta(days=30)


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    return _password_hash.verify(password, stored_hash)


def create_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()
