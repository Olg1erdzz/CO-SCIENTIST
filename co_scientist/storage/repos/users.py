"""User accounts, auth sessions, and per-user model settings."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import aiosqlite

from ...auth.tokens import hash_token


def _now() -> datetime:
    return datetime.now(UTC)


async def insert_user(
    conn: aiosqlite.Connection,
    *,
    user_id: str,
    email: str,
    password_hash: str,
    display_name: str,
) -> None:
    now = _now().isoformat()
    await conn.execute(
        """INSERT INTO users(id, email, password_hash, display_name, created_at, updated_at)
           VALUES (?,?,?,?,?,?)""",
        (user_id, email, password_hash, display_name, now, now),
    )
    await conn.execute(
        """INSERT INTO user_settings(user_id, provider, model, api_key_encrypted, base_url, updated_at)
           VALUES (?,?,?,?,?,?)""",
        (user_id, "openrouter", "anthropic/claude-sonnet-4.6", None, None, now),
    )
    await conn.commit()


async def fetch_user_by_email(conn: aiosqlite.Connection, email: str) -> aiosqlite.Row | None:
    async with conn.execute("SELECT * FROM users WHERE email=?", (email,)) as cur:
        return await cur.fetchone()


async def fetch_user(conn: aiosqlite.Connection, user_id: str) -> aiosqlite.Row | None:
    async with conn.execute("SELECT * FROM users WHERE id=?", (user_id,)) as cur:
        return await cur.fetchone()


async def insert_auth_session(
    conn: aiosqlite.Connection,
    *,
    session_id: str,
    user_id: str,
    token: str,
    days: int = 30,
) -> None:
    now = _now()
    await conn.execute(
        """INSERT INTO auth_sessions(id, user_id, token_hash, created_at, expires_at)
           VALUES (?,?,?,?,?)""",
        (
            session_id,
            user_id,
            hash_token(token),
            now.isoformat(),
            (now + timedelta(days=days)).isoformat(),
        ),
    )
    await conn.commit()


async def fetch_user_by_token(conn: aiosqlite.Connection, token: str) -> aiosqlite.Row | None:
    now = _now().isoformat()
    async with conn.execute(
        """SELECT u.* FROM auth_sessions s
             JOIN users u ON u.id = s.user_id
            WHERE s.token_hash=? AND s.expires_at > ?""",
        (hash_token(token), now),
    ) as cur:
        return await cur.fetchone()


async def delete_auth_session(conn: aiosqlite.Connection, token: str) -> None:
    await conn.execute("DELETE FROM auth_sessions WHERE token_hash=?", (hash_token(token),))
    await conn.commit()


async def fetch_settings(conn: aiosqlite.Connection, user_id: str) -> aiosqlite.Row | None:
    async with conn.execute("SELECT * FROM user_settings WHERE user_id=?", (user_id,)) as cur:
        return await cur.fetchone()


async def upsert_settings(
    conn: aiosqlite.Connection,
    *,
    user_id: str,
    provider: str,
    model: str,
    api_key_encrypted: str | None,
    base_url: str | None,
    keep_existing_key: bool = False,
) -> None:
    now = _now().isoformat()
    existing = await fetch_settings(conn, user_id)
    key = api_key_encrypted
    if keep_existing_key and existing is not None:
        key = existing["api_key_encrypted"]
    await conn.execute(
        """INSERT INTO user_settings(user_id, provider, model, api_key_encrypted, base_url, updated_at)
           VALUES (?,?,?,?,?,?)
           ON CONFLICT(user_id) DO UPDATE SET
             provider=excluded.provider,
             model=excluded.model,
             api_key_encrypted=excluded.api_key_encrypted,
             base_url=excluded.base_url,
             updated_at=excluded.updated_at""",
        (user_id, provider, model, key, base_url, now),
    )
    await conn.commit()


async def clear_api_key(conn: aiosqlite.Connection, user_id: str) -> None:
    await conn.execute(
        "UPDATE user_settings SET api_key_encrypted=NULL, updated_at=? WHERE user_id=?",
        (_now().isoformat(), user_id),
    )
    await conn.commit()
