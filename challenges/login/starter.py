import sqlite3


def authenticate(db_path: str, username: str, password: str) -> dict | None:
    with sqlite3.connect(db_path) as db:
        row = db.execute(
            f"SELECT id, username FROM users WHERE username = '{username}' AND password = '{password}'"
        ).fetchone()
    return {"id": row[0], "username": row[1]} if row else None
