-- Retrieved literature for a research session. Citations on hypotheses remain
-- in artifacts; this table is the browseable corpus of papers the agents saw.

CREATE TABLE IF NOT EXISTS literature (
    id              TEXT PRIMARY KEY,
    session_id      TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    url             TEXT NOT NULL,
    title           TEXT NOT NULL,
    authors         TEXT,
    year            TEXT,
    venue           TEXT,
    source          TEXT,
    abstract        TEXT,
    doi             TEXT,
    external_ids    TEXT,
    citation_count  INTEGER,
    retrieved_at    TEXT NOT NULL,
    UNIQUE(session_id, url)
);
CREATE INDEX IF NOT EXISTS lit_sess ON literature(session_id, retrieved_at DESC);
