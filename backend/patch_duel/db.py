import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from challenges.catalog import challenge

MIGRATION_1 = """
CREATE TABLE rounds (
 id TEXT PRIMARY KEY, session TEXT NOT NULL, create_key TEXT NOT NULL,
 challenge TEXT NOT NULL, version TEXT NOT NULL, seed INTEGER NOT NULL,
 mode TEXT NOT NULL, model TEXT, digest TEXT, created REAL NOT NULL, deadline REAL NOT NULL,
 state TEXT NOT NULL DEFAULT 'active', opponent_status TEXT NOT NULL DEFAULT 'thinking',
 opponent_error TEXT, revision INTEGER NOT NULL DEFAULT 0, draft TEXT NOT NULL,
 finalize_key TEXT, last_public REAL NOT NULL DEFAULT 0, UNIQUE(session, create_key)
);
CREATE TABLE drafts (
 round_id TEXT NOT NULL REFERENCES rounds(id), revision INTEGER NOT NULL,
 source TEXT NOT NULL, saved REAL NOT NULL, PRIMARY KEY(round_id, revision)
);
CREATE TABLE submissions (
 round_id TEXT NOT NULL REFERENCES rounds(id), side TEXT NOT NULL,
 source TEXT NOT NULL, hash TEXT NOT NULL, received REAL NOT NULL,
 elapsed REAL NOT NULL, explanation TEXT, metadata TEXT NOT NULL DEFAULT '{}',
 PRIMARY KEY(round_id, side)
);
CREATE TABLE jobs (
 id TEXT PRIMARY KEY, round_id TEXT NOT NULL REFERENCES rounds(id),
 kind TEXT NOT NULL, side TEXT, source TEXT, status TEXT NOT NULL DEFAULT 'pending',
 attempts INTEGER NOT NULL DEFAULT 0, lease_until REAL, owner TEXT, created REAL NOT NULL,
 error TEXT
);
CREATE INDEX jobs_queue ON jobs(status,kind,created);
CREATE TABLE evaluation_results (
 job_id TEXT PRIMARY KEY REFERENCES jobs(id), result TEXT NOT NULL, finished REAL NOT NULL
);
CREATE TABLE runtime (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated REAL NOT NULL);
PRAGMA user_version = 1;
"""


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                for statement in MIGRATION_1.split(";"):
                    if statement.strip():
                        db.execute(statement)
                version = 1
            if version == 1:
                db.execute("ALTER TABLE rounds ADD COLUMN challenge_snapshot TEXT")
                for row in db.execute("SELECT id,challenge FROM rounds").fetchall():
                    db.execute(
                        "UPDATE rounds SET challenge_snapshot=? WHERE id=?",
                        (json.dumps(challenge(row["challenge"])), row["id"]),
                    )
                db.execute("PRAGMA user_version=2")
                db.commit()
            elif version != 2:
                raise RuntimeError("Unsupported database migration version")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=10000")
        return db

    @contextmanager
    def transaction(self):
        db = self.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()
