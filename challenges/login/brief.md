def authenticate(db_path: str, username: str, password: str) -> dict | None
The synthetic SQLite table is users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT). Return {"id": int, "username": str} only when both strings exactly match the same record. Incorrect credentials, unknown users and non-string values return None. Preserve case, whitespace, apostrophes and Unicode. Do not trim, lowercase or reject punctuation. Return no password or extra fields and leave the database unchanged. These are fake lab credentials, not a production password design.

Edit only submission.py using Python standard library. Keep the callable signature and exact return schema. Stdout is reserved for the runner JSON-line protocol; optional diagnostics go to stderr within the output limit.
