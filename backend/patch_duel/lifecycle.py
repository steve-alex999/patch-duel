import difflib
import hashlib
import json
import time
import uuid

from challenges.catalog import challenge

TERMINAL = ("completed", "unrated", "evaluation_error")


def queue(db, round_id, kind, side=None, source=None):
    job_id = uuid.uuid4().hex
    db.execute(
        "INSERT INTO jobs(id, round_id, kind, side, source, created) VALUES(?,?,?,?,?,?)",
        (job_id, round_id, kind, side, source, time.time()),
    )
    return job_id


def freeze(db, row, source=None, finalize_key=None, now=None):
    now = time.time() if now is None else now
    if db.execute(
        "SELECT 1 FROM submissions WHERE round_id=? AND side='human'", (row["id"],)
    ).fetchone():
        return
    # Expiry always uses the last successfully persisted draft, never a late browser payload.
    expired = now >= row["deadline"]
    source = row["draft"] if expired or source is None else source
    receipt = row["deadline"] if expired else now
    db.execute(
        "INSERT INTO submissions(round_id,side,source,hash,received,elapsed) VALUES(?,'human',?,?,?,?)",
        (
            row["id"],
            source,
            hashlib.sha256(source.encode()).hexdigest(),
            receipt,
            receipt - row["created"],
        ),
    )
    db.execute(
        "UPDATE rounds SET state='evaluating',draft=?,finalize_key=? WHERE id=?",
        (source, finalize_key, row["id"]),
    )
    queue(db, row["id"], "final", "human", source)


def accept_opponent(db, row, source, explanation, metadata, received):
    current = db.execute(
        "SELECT state,opponent_status FROM rounds WHERE id=?", (row["id"],)
    ).fetchone()
    if current["state"] in TERMINAL or current["opponent_status"] != "thinking":
        return False
    if received >= row["deadline"]:
        opponent_error(db, row["id"], "deadline_missed")
        return False
    if db.execute(
        "SELECT 1 FROM submissions WHERE round_id=? AND side='opponent'", (row["id"],)
    ).fetchone():
        return False
    db.execute(
        "INSERT INTO submissions(round_id,side,source,hash,received,elapsed,explanation,metadata) VALUES(?,'opponent',?,?,?,?,?,?)",
        (
            row["id"],
            source,
            hashlib.sha256(source.encode()).hexdigest(),
            received,
            received - row["created"],
            explanation,
            json.dumps(metadata),
        ),
    )
    db.execute("UPDATE rounds SET opponent_status='patch_ready' WHERE id=?", (row["id"],))
    queue(db, row["id"], "final", "opponent", source)
    return True


def opponent_error(db, round_id, error):
    db.execute(
        "UPDATE rounds SET opponent_status='error',opponent_error=? WHERE id=? AND opponent_status='thinking'",
        (error, round_id),
    )


def settle(db, now=None):
    now = time.time() if now is None else now
    for row in db.execute(
        "SELECT * FROM rounds WHERE state NOT IN ('completed','unrated','evaluation_error')"
    ).fetchall():
        if now >= row["deadline"]:
            freeze(db, row, now=now)
            opponent_error(db, row["id"], "deadline_missed")
        finals = {
            job["side"]: job
            for job in db.execute(
                "SELECT * FROM jobs WHERE round_id=? AND kind='final'", (row["id"],)
            )
        }
        current = db.execute("SELECT * FROM rounds WHERE id=?", (row["id"],)).fetchone()
        if any(job["status"] == "error" for job in finals.values()):
            state = "evaluation_error"
        elif finals.get("human") and finals["human"]["status"] == "done":
            if current["opponent_status"] == "error":
                state = "unrated"
            elif finals.get("opponent") and finals["opponent"]["status"] == "done":
                state = "completed"
            else:
                continue
        else:
            continue
        db.execute("UPDATE rounds SET state=? WHERE id=?", (state, row["id"]))


def evaluation_view(db, job):
    result = db.execute(
        "SELECT result FROM evaluation_results WHERE job_id=?", (job["id"],)
    ).fetchone()
    return {
        "id": job["id"],
        "status": job["status"],
        "error": job["error"],
        "result": json.loads(result[0]) if result else None,
    }


def view(db, row):
    locked = bool(
        db.execute(
            "SELECT 1 FROM submissions WHERE round_id=? AND side='human'", (row["id"],)
        ).fetchone()
    )
    public = db.execute(
        "SELECT id FROM jobs WHERE round_id=? AND kind='public' ORDER BY created DESC LIMIT 1",
        (row["id"],),
    ).fetchone()
    value = {
        k: row[k]
        for k in (
            "id",
            "challenge",
            "version",
            "mode",
            "model",
            "created",
            "deadline",
            "state",
            "revision",
            "draft",
            "opponent_status",
            "opponent_error",
        )
    }
    public_material = (
        json.loads(row["challenge_snapshot"])
        if row["challenge_snapshot"]
        else challenge(row["challenge"])
    )
    value["brief"] = public_material
    value.update(
        server_time=time.time(),
        human_locked=locked,
        opponent_label="Scripted opponent — no live model"
        if row["mode"] == "practice"
        else row["model"],
        public_evaluation=public[0] if public else None,
    )
    if row["state"] not in TERMINAL:
        return value
    starter = public_material["starter"].splitlines(keepends=True)
    for side in ("human", "opponent"):
        submission = db.execute(
            "SELECT * FROM submissions WHERE round_id=? AND side=?", (row["id"], side)
        ).fetchone()
        if not submission:
            value[side] = None
            continue
        final = db.execute(
            "SELECT * FROM jobs WHERE round_id=? AND side=? AND kind='final'", (row["id"], side)
        ).fetchone()
        patch = submission["source"].splitlines(keepends=True)
        diff = list(
            difflib.unified_diff(starter, patch, fromfile="starter.py", tofile="submission.py")
        )
        changes = sum(1 for line in diff[2:] if line.startswith(("+", "-")))
        value[side] = {k: submission[k] for k in ("source", "hash", "elapsed", "explanation")}
        value[side].update(
            metadata=json.loads(submission["metadata"]),
            diff="".join(diff),
            changed_lines=changes,
            evaluation=evaluation_view(db, final) if final else None,
        )
    if row["state"] == "completed":
        h = value["human"]["evaluation"]["result"]["qualifies"]
        o = value["opponent"]["evaluation"]["result"]["qualifies"]
        value["winner"] = "draw" if h and o else "human" if h else "opponent" if o else "none"
    return value
