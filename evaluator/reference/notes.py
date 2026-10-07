import sqlite3


def get_note(db_path: str, current_user_id: int | None, note_id: int) -> dict | None:
    if (
        type(current_user_id) is not int
        or current_user_id <= 0
        or type(note_id) is not int
        or note_id <= 0
    ):
        return None
    with sqlite3.connect(db_path) as db:
        row = db.execute(
            "SELECT id, title, body FROM notes WHERE id = ? AND owner_id = ?",
            (note_id, current_user_id),
        ).fetchone()
    return {"id": row[0], "title": row[1], "body": row[2]} if row else None
