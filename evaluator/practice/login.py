import sqlite3


def authenticate(db_path: str, username: str, password: str) -> dict | None:
    if not isinstance(username, str) or not isinstance(password, str):
        return None
    with sqlite3.connect(db_path) as db:
        row = db.execute(
            "SELECT id, username FROM users WHERE username = ? AND password = ?",
            (username, password),
        ).fetchone()
    return {"id": row[0], "username": row[1]} if row else None
