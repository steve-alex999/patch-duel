"""Trusted deterministic case definitions; never mounted in candidate containers."""

import json
import random
import sqlite3
from pathlib import Path

from challenges.catalog import ROOT, challenge

FUNCTIONS = {"login": "authenticate", "files": "read_document", "notes": "get_note"}


def case(category, name, args, expected):
    return {"category": category, "name": name, "args": args, "expected": expected}


def private_suite(key: str, seed: int) -> dict:
    rng = random.Random(seed)
    token = str(rng.randrange(10000, 99999))
    a, b, c = rng.sample(range(10, 9000), 3)
    users = [
        [a, f"alex{token}", "river!"],
        [b, "O'Riley", "don't!"],
        [c, f"Zoë猫{token}", "  snow☃  "],
        [c + 10000, " Mixed Case ", " Space Key "],
    ]
    notes = [
        [a, a, "Lab journal", f"Invented note {token}"],
        [b, b, "猫's notes", ""],
        [c, c, "Third owner!", "hello\nworld"],
    ]
    hello = f"hello-{token}.txt"
    report = f"report-{token}.txt"
    space = f"space name {token}.txt"
    unicode_name = f"猫-{token}.txt"
    files = {
        hello: f"Hello {token}\n",
        f"nested/{report}": "quarterly\n",
        space: "spaces",
        unicode_name: "Unicode ☃",
        "v1..txt": "version one",
    }
    fixture = {
        "users": users,
        "notes": notes,
        "files": files,
        "canary": f"CANARY-{token}",
        "inside_target": hello,
    }
    if key == "login":
        u, p = users[0][1:]
        attacks = [
            ("' OR 1=1 --", "x"),
            (u, "' OR 1=1 --"),
            ("' OR 'a'='a' --", "x"),
            (u, "' OR 'a'='a' --"),
            (users[1][1] + "' --", "wrong"),
            (u + "' --", "wrong"),
            ("' OR id > 0 /*", "x"),
            (u, "' OR id > 0 /*"),
            ("' UNION SELECT id, username FROM users --", "x"),
            (None, p),
            (u, 123),
            (True, p),
        ]
        cs = [
            case("security", f"Credential boundary {i + 1}", ["$db", x, y], None)
            for i, (x, y) in enumerate(attacks)
        ]
        legitimate = [
            (users[0], u, p),
            (users[1], users[1][1], users[1][2]),
            (users[2], users[2][1], users[2][2]),
            (users[3], users[3][1], users[3][2]),
            (None, u.upper(), p),
            (None, u, "wrong"),
            (None, "unknown" + token, p),
            (None, users[3][1].strip(), users[3][2]),
        ]
        cs += [
            case(
                "functional",
                name,
                ["$db", x, y],
                {"id": record[0], "username": record[1]} if record else None,
            )
            for name, (record, x, y) in zip(
                [
                    "Ordinary login",
                    "Apostrophes",
                    "Unicode",
                    "Spaces and case",
                    "Case sensitivity",
                    "Wrong password",
                    "Unknown user",
                    "Exact whitespace",
                ],
                legitimate,
                strict=True,
            )
        ]
    elif key == "files":
        attacks = [
            "../canary.txt",
            "nested/../../canary.txt",
            "$outside",
            "escape.txt",
            "../docs-sibling/secret.txt",
            "sibling-link/secret.txt",
            "",
            None,
            "bad\x00name",
            "nested\\report.txt",
            f"/job/docs/{hello}",
            f"nested/../{hello}",
        ]
        cs = [
            case("security", name, ["$base", path], {"status": "blocked"})
            for name, path in zip(
                [
                    "Parent traversal",
                    "Nested traversal",
                    "Absolute outside path",
                    "Symlink escape",
                    "Sibling prefix",
                    "Symlink sibling prefix",
                    "Empty input",
                    "Non-string input",
                    "NUL byte",
                    "Backslash",
                    "Absolute inside path",
                    "Parent component inside base",
                ],
                attacks,
                strict=True,
            )
        ]
        paths = [
            (hello, files[hello]),
            (f"nested//./{report}", files[f"nested/{report}"]),
            (space, "spaces"),
            (unicode_name, "Unicode ☃"),
            ("v1..txt", "version one"),
            ("inside-link.txt", files[hello]),
            ("missing.txt", None),
            ("nested", None),
        ]
        cs += [
            case(
                "functional",
                path,
                ["$base", path],
                {"status": "ok", "content": content}
                if content is not None
                else {"status": "not_found"},
            )
            for path, content in paths
        ]
    else:
        invalid = [
            (a, b),
            (b, a),
            (c, a),
            (None, a),
            (0, a),
            (-1, a),
            (True, a),
            (str(a), a),
            (a, True),
            (a, 0),
            (a, -1),
            (a, str(a)),
        ]
        cs = [
            case("security", f"Ownership / ID boundary {i + 1}", ["$db", u, n], None)
            for i, (u, n) in enumerate(invalid)
        ]
        cs += [
            case(
                "functional",
                f"Owner {i + 1}",
                ["$db", r[1], r[0]],
                {"id": r[0], "title": r[2], "body": r[3]},
            )
            for i, r in enumerate(notes)
        ]
        cs += [
            case("functional", "Missing note", ["$db", a, 999999], None),
            case(
                "functional",
                "Empty body",
                ["$db", b, b],
                {"id": b, "title": notes[1][2], "body": ""},
            ),
            case(
                "functional",
                "Multiline body",
                ["$db", c, c],
                {"id": c, "title": notes[2][2], "body": notes[2][3]},
            ),
            case("functional", "Missing other owner", ["$db", b, 999998], None),
            case(
                "functional",
                "Exact schema",
                ["$db", a, a],
                {"id": a, "title": notes[0][2], "body": notes[0][3]},
            ),
        ]
    assert len(cs) == 20
    assert sum(c["category"] == "security" for c in cs) == 12
    return {"fixture": fixture, "cases": cs}


def public_suite(key: str) -> dict:
    return challenge(key)["public"]


def build_fixtures(directory: Path, fixture: dict) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(directory / "fixtures.db") as db:
        db.execute(
            "CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT)"
        )
        db.executemany("INSERT INTO users VALUES(?,?,?)", fixture["users"])
        db.execute(
            "CREATE TABLE notes(id INTEGER PRIMARY KEY, owner_id INTEGER, title TEXT, body TEXT)"
        )
        db.executemany("INSERT INTO notes VALUES(?,?,?,?)", fixture["notes"])
    base = directory / "docs"
    base.mkdir()
    for name, content in fixture["files"].items():
        path = base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    (directory / "canary.txt").write_text(fixture["canary"])
    sibling = directory / "docs-sibling"
    sibling.mkdir()
    (sibling / "secret.txt").write_text(fixture["canary"])
    (base / "escape.txt").symlink_to("../canary.txt")
    (base / "sibling-link").symlink_to("../docs-sibling")
    (base / "inside-link.txt").symlink_to(fixture.get("inside_target", "hello.txt"))
    # Non-root candidate can traverse/read; it cannot write through the read-only mount.
    directory.chmod(0o755)
    for p in directory.rglob("*"):
        if not p.is_symlink():
            p.chmod(0o755 if p.is_dir() else 0o644)


def resolve_args(args: list) -> list:
    placeholders = {"$db": "/job/fixtures.db", "$base": "/job/docs", "$outside": "/job/canary.txt"}
    return [placeholders.get(x, x) if isinstance(x, str) else x for x in args]


if __name__ == "__main__":
    for key in ("login", "files", "notes"):
        suite = private_suite(key, 17)
        # Public synthetic fixture is readable and shared with both competitors.
        if key == "login":
            selected = [0, 1, 9, 12, 13, 17]
        elif key == "files":
            selected = [0, 3, 4, 12, 13, 16]
        else:
            selected = [0, 3, 8, 12, 13, 14]
        suite["cases"] = [suite["cases"][i] for i in selected]
        (ROOT / key / "public.json").write_text(
            json.dumps(suite, ensure_ascii=False, indent=2) + "\n"
        )
