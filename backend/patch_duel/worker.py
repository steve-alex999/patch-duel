"""Trusted worker: model requests and two container slots progress independently."""

import json
import logging
import signal
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from evaluator.judge import EvaluationUnavailable, cleanup, evaluate, runtime_ready
from patch_duel.config import Settings
from patch_duel.db import Store
from patch_duel.lifecycle import accept_opponent, opponent_error, settle
from patch_duel.opponent import OpponentUnavailable, generate

LOG = logging.getLogger("patch_duel.worker")
PRACTICE_DELAY = 0.8  # Display delay only; no model inference occurs.


class Worker:
    def __init__(self, settings=None):
        self.settings = settings or Settings()
        self.store = Store(self.settings.database)
        self.owner = uuid.uuid4().hex
        self.stop = threading.Event()
        self.grading = ThreadPoolExecutor(max_workers=2, thread_name_prefix="judge")
        self.model = ThreadPoolExecutor(max_workers=1, thread_name_prefix="opponent")
        self.running = {}
        self.last_check = 0
        self.docker = False
        self.detail = "Not checked"

    def heartbeat(self):
        now = time.time()
        if now - self.last_check >= 5:
            self.docker, self.detail = runtime_ready()
            self.last_check = now
        with self.store.transaction() as db:
            for key, value in (
                ("worker", self.owner),
                ("docker", "ready" if self.docker else self.detail),
            ):
                db.execute(
                    "INSERT INTO runtime VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated=excluded.updated",
                    (key, value, now),
                )
            for jid in self.running:
                db.execute(
                    "UPDATE jobs SET lease_until=? WHERE id=? AND owner=? AND status='running'",
                    (now + 45, jid, self.owner),
                )
            stale = db.execute(
                "SELECT * FROM jobs WHERE status='running' AND lease_until < ?", (now,)
            ).fetchall()
            for job in stale:
                if job["kind"] == "generate":
                    # Never issue a second model generation after interrupted work.
                    db.execute(
                        "UPDATE jobs SET status='error',error='generation_interrupted' WHERE id=?",
                        (job["id"],),
                    )
                    opponent_error(db, job["round_id"], "generation_interrupted")
                elif job["attempts"] < 2:
                    db.execute(
                        "UPDATE jobs SET status='pending',owner=NULL,lease_until=NULL WHERE id=?",
                        (job["id"],),
                    )
                else:
                    db.execute(
                        "UPDATE jobs SET status='error',error='Evaluation unavailable: job lease expired' WHERE id=?",
                        (job["id"],),
                    )
            settle(db, now)

    def claim(self, model):
        with self.store.transaction() as db:
            kind = "kind='generate'" if model else "kind IN ('public','final')"
            running = db.execute(
                "SELECT count(*) FROM jobs WHERE status='running' AND " + kind
            ).fetchone()[0]
            if running >= (1 if model else 2):
                return None
            job = db.execute(
                "SELECT * FROM jobs WHERE status='pending' AND "
                + kind
                + " ORDER BY created LIMIT 1"
            ).fetchone()
            if job is None:
                return None
            db.execute(
                "UPDATE jobs SET status='running',owner=?,lease_until=?,attempts=attempts+1 WHERE id=?",
                (self.owner, time.time() + 45, job["id"]),
            )
            return dict(db.execute("SELECT * FROM jobs WHERE id=?", (job["id"],)).fetchone())

    def execute(self, job):
        with self.store.connect() as db:
            row = dict(db.execute("SELECT * FROM rounds WHERE id=?", (job["round_id"],)).fetchone())
        try:
            if job["kind"] == "generate":
                if row["opponent_status"] != "thinking" or time.time() >= row["deadline"]:
                    raise OpponentUnavailable("deadline_missed")
                if row["mode"] == "practice":
                    self.stop.wait(PRACTICE_DELAY)
                    if self.stop.is_set():
                        raise OpponentUnavailable("generation_interrupted")
                    source = (
                        Path(__file__).resolve().parents[2]
                        / "evaluator"
                        / "practice"
                        / (row["challenge"] + ".py")
                    ).read_text()
                    explanation = None
                    received = time.time()
                    metadata = {"kind": "scripted", "display_delay": PRACTICE_DELAY}
                else:
                    # Model choice and digest are frozen per round, even if .env changes.
                    patch, received, metadata = generate(
                        replace(self.settings, model=row["model"]),
                        row["challenge"],
                        row["deadline"],
                        json.loads(row["challenge_snapshot"]),
                    )
                    source, explanation = patch.source, patch.explanation
                    metadata.update(model=row["model"], digest=row["digest"])
                with self.store.transaction() as db:
                    owned = db.execute(
                        "SELECT 1 FROM jobs WHERE id=? AND owner=? AND status='running'",
                        (job["id"], self.owner),
                    ).fetchone()
                    if owned:
                        accept_opponent(db, row, source, explanation, metadata, received)
                        db.execute(
                            "UPDATE jobs SET status='done',lease_until=NULL WHERE id=?",
                            (job["id"],),
                        )
                        settle(db)
            else:
                result = evaluate(
                    row["challenge"],
                    job["source"],
                    row["seed"],
                    job["kind"] == "final",
                    job["id"],
                    json.loads(row["challenge_snapshot"]),
                    self.stop,
                )
                with self.store.transaction() as db:
                    owned = db.execute(
                        "SELECT 1 FROM jobs WHERE id=? AND owner=? AND status='running'",
                        (job["id"], self.owner),
                    ).fetchone()
                    if owned:
                        db.execute(
                            "INSERT OR REPLACE INTO evaluation_results VALUES(?,?,?)",
                            (job["id"], json.dumps(result), time.time()),
                        )
                        db.execute(
                            "UPDATE jobs SET status='done',error=NULL,lease_until=NULL WHERE id=?",
                            (job["id"],),
                        )
                        settle(db)
        except OpponentUnavailable as exc:
            with self.store.transaction() as db:
                db.execute(
                    "UPDATE jobs SET status='error',error=?,lease_until=NULL WHERE id=? AND owner=? AND status='running'",
                    (str(exc), job["id"], self.owner),
                )
                opponent_error(db, row["id"], str(exc))
                settle(db)
        except EvaluationUnavailable as exc:
            with self.store.transaction() as db:
                status = "pending" if job["attempts"] < 2 and not self.stop.is_set() else "error"
                db.execute(
                    "UPDATE jobs SET status=?,error=?,lease_until=NULL WHERE id=? AND owner=? AND status='running'",
                    (status, "Evaluation unavailable: " + str(exc), job["id"], self.owner),
                )
                settle(db)
        except Exception:
            LOG.exception("Unexpected trusted worker failure in job %s", job["id"])
            with self.store.transaction() as db:
                db.execute(
                    "UPDATE jobs SET status='error',error='Evaluation unavailable: trusted worker failure',lease_until=NULL WHERE id=? AND owner=? AND status='running'",
                    (job["id"], self.owner),
                )
                if job["kind"] == "generate":
                    opponent_error(db, row["id"], "provider_worker_failure")
                settle(db)

    def tick(self):
        for jid, (future, kind) in list(self.running.items()):
            if future.done():
                future.result()  # Do not swallow unexpected worker task exceptions.
                del self.running[jid]
        self.heartbeat()
        models = sum(kind == "generate" for _, kind in self.running.values())
        grades = len(self.running) - models
        if models < 1:
            job = self.claim(True)
            if job:
                self.running[job["id"]] = (self.model.submit(self.execute, job), "generate")
        if grades < 2:
            job = self.claim(False)
            if job:
                self.running[job["id"]] = (self.grading.submit(self.execute, job), job["kind"])

    def run(self):
        try:
            while not self.stop.is_set():
                self.tick()
                self.stop.wait(0.25)
        finally:
            self.stop.set()
            cleanup()
            self.grading.shutdown(wait=True, cancel_futures=True)
            # A native request cannot be retried; mark its lease interrupted on shutdown.
            with self.store.transaction() as db:
                for job in db.execute(
                    "SELECT * FROM jobs WHERE owner=? AND status='running'", (self.owner,)
                ).fetchall():
                    if job["kind"] == "generate":
                        opponent_error(db, job["round_id"], "generation_interrupted")
                        db.execute(
                            "UPDATE jobs SET status='error',error='generation_interrupted' WHERE id=?",
                            (job["id"],),
                        )
                    else:
                        db.execute("UPDATE jobs SET lease_until=0 WHERE id=?", (job["id"],))
                db.execute("DELETE FROM runtime WHERE key='worker' AND value=?", (self.owner,))
            self.model.shutdown(wait=False, cancel_futures=True)


def main():
    logging.basicConfig(level=logging.INFO)
    worker = Worker()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: worker.stop.set())
    worker.run()


if __name__ == "__main__":
    main()
