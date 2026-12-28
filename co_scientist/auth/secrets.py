"""Fernet encryption for per-user API keys. The master key lives in data_dir."""

from __future__ import annotations

from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

_KEY_NAME = ".fernet_key"


def _fernet(data_dir: Path) -> Fernet:
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / _KEY_NAME
    if not path.is_file():
        path.write_bytes(Fernet.generate_key())
        path.chmod(0o600)
    return Fernet(path.read_bytes().strip())


def encrypt_secret(data_dir: Path, plaintext: str) -> str:
    return _fernet(data_dir).encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(data_dir: Path, token: str) -> str | None:
    try:
        return _fernet(data_dir).decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None


def key_hint(plaintext: str) -> str:
    cleaned = plaintext.strip()
    if len(cleaned) <= 4:
        return "••••"
    return f"••••{cleaned[-4:]}"
