-- Migration 0006: authenticated users, per-user research history, literature corpus.

CREATE TABLE IF NOT EXISTS users (
    id              TEXT PRIMARY KEY,
    email           TEXT NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,
    display_name    TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    id              TEXT PRIMARY KEY,
    user_id         TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash      TEXT NOT NULL UNIQUE,
    created_at      TEXT NOT NULL,
    expires_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS auth_sessions_user ON auth_sessions(user_id, expires_at);

CREATE TABLE IF NOT EXISTS user_settings (
    user_id             TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    provider            TEXT NOT NULL DEFAULT 'openrouter',
    model               TEXT NOT NULL DEFAULT 'anthropic/claude-sonnet-4.6',
    api_key_encrypted   TEXT,
    base_url            TEXT,
    updated_at          TEXT NOT NULL
);

ALTER TABLE sessions ADD COLUMN user_id TEXT REFERENCES users(id) ON DELETE CASCADE;
ALTER TABLE sessions ADD COLUMN title TEXT;
ALTER TABLE sessions ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sessions ADD COLUMN language TEXT NOT NULL DEFAULT 'zh';
ALTER TABLE sessions ADD COLUMN stage TEXT NOT NULL DEFAULT 'planning';
ALTER TABLE sessions ADD COLUMN provider TEXT;
ALTER TABLE sessions ADD COLUMN model TEXT;
ALTER TABLE sessions ADD COLUMN literature_sources TEXT;
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id, pinned DESC, updated_at DESC);

CREATE TABLE IF NOT EXISTS papers (
    id               TEXT PRIMARY KEY,
    session_id       TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    source           TEXT NOT NULL,
    title            TEXT NOT NULL,
    authors          TEXT NOT NULL DEFAULT '[]',
    year             INTEGER,
    venue            TEXT,
    citation_count   INTEGER,
    abstract         TEXT,
    url              TEXT NOT NULL,
    doi              TEXT,
    arxiv_id         TEXT,
    pmid             TEXT,
    relevance_note   TEXT,
    created_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS papers_sess ON papers(session_id, source, year DESC);
CREATE UNIQUE INDEX IF NOT EXISTS papers_sess_url ON papers(session_id, url);
