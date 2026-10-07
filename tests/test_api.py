import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from patch_duel.api import create_app
from patch_duel.config import Settings
from patch_duel.lifecycle import queue
from patch_duel.opponent import OpponentUnavailable
from patch_duel.worker import Worker

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.docker


@pytest.fixture
def environment(tmp_path, docker_runtime):
    settings = Settings(data_dir=tmp_path)
    app = create_app(settings)
    worker = Worker(settings)
    worker.heartbeat()
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        yield client, worker, app.state.store
    worker.stop.set()
    worker.grading.shutdown(wait=True, cancel_futures=True)
    worker.model.shutdown(wait=True, cancel_futures=True)


def start(client, challenge="notes", key="new", mode="practice"):
    response = client.post(
        "/api/rounds", json={"challenge": challenge, "mode": mode, "idempotency_key": key}
    )
    assert response.status_code == 200, response.text
    return response.json()


def finish_work(worker, store, rid, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        worker.tick()
        with store.connect() as db:
            row = db.execute("SELECT * FROM rounds WHERE id=?", (rid,)).fetchone()
            if row["state"] in ("completed", "unrated", "evaluation_error"):
                return row
        time.sleep(0.1)
    pytest.fail("Worker did not finish real grading within timeout")


def test_session_origin_host_and_bounded_sources(environment):
    client, worker, store = environment
    assert client.get("/api/challenges").status_code == 200
    cookie = client.cookies.get("patch_duel_session")
    assert len(cookie) == 64
    assert (
        client.post(
            "/api/rounds", headers={"Origin": "https://unrelated.example"}, json={}
        ).status_code
        == 403
    )
    assert client.get("/api/history", headers={"Host": "attacker.example"}).status_code == 403
    assert client.get("/api/history", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    r = start(client)
    assert (
        client.patch(
            f"/api/rounds/{r['id']}/draft", json={"source": "☃" * 12000, "revision": 0}
        ).status_code
        == 422
    )
    with TestClient(
        create_app(Settings(data_dir=store.path.parent)), base_url="http://127.0.0.1:8000"
    ) as stranger:
        assert stranger.get(f"/api/rounds/{r['id']}").status_code == 404


def test_create_duplicate_and_draft_revision_conflicts(environment):
    client, worker, store = environment
    r = start(client, key="same")
    assert start(client, key="same")["id"] == r["id"]
    assert (
        client.post(
            "/api/rounds",
            json={"challenge": "login", "mode": "practice", "idempotency_key": "same"},
        ).status_code
        == 409
    )
    path = f"/api/rounds/{r['id']}/draft"
    assert client.patch(path, json={"source": "saved", "revision": 0}).json()["revision"] == 1
    assert client.patch(path, json={"source": "stale", "revision": 0}).status_code == 409
    assert client.get(f"/api/rounds/{r['id']}").json()["draft"] == "saved"


def test_atomic_lock_duplicates_redaction_and_history_restart(environment):
    client, worker, store = environment
    r = start(client, "login")
    source = (ROOT / "evaluator/reference/login.py").read_text()
    payload = {"source": source, "revision": 0, "idempotency_key": "lock"}
    path = f"/api/rounds/{r['id']}/finalize"
    locked = client.post(path, json=payload)
    assert locked.status_code == 200
    assert locked.json()["draft"] == source
    assert client.post(path, json=payload).status_code == 200
    assert client.post(path, json={**payload, "idempotency_key": "second"}).status_code == 409
    with store.connect() as db:
        human_job = db.execute("SELECT id FROM jobs WHERE kind='final'").fetchone()[0]
        assert db.execute("SELECT count(*) FROM submissions WHERE side='human'").fetchone()[0] == 1
    assert client.get(f"/api/evaluations/{human_job}").status_code == 404
    active = client.get(f"/api/rounds/{r['id']}").json()
    assert active["opponent"] is None
    assert "seed" not in active
    final = finish_work(worker, store, r["id"])
    assert final["state"] == "completed"
    result = client.get(f"/api/rounds/{r['id']}").json()
    assert result["winner"] == "draw"
    assert result["human"]["evaluation"]["result"]["total"] == 100
    assert result["opponent_label"] == "Scripted opponent — no live model"
    assert client.get(f"/api/evaluations/{human_job}").status_code == 200
    cookies = dict(client.cookies)
    with TestClient(
        create_app(Settings(data_dir=store.path.parent)), base_url="http://127.0.0.1:8000"
    ) as restarted:
        restarted.cookies.update(cookies)
        history = restarted.get("/api/history").json()
        assert history["total"] == 1
        restored = restarted.get(f"/api/rounds/{r['id']}").json()
        assert restored["human"] == result["human"]
        assert restored["opponent"] == result["opponent"]


def test_one_pending_public_run_and_rate_limit(environment):
    client, worker, store = environment
    r = start(client)
    path = f"/api/rounds/{r['id']}/public-tests"
    first = client.post(path, json={"source": "def get_note(*args): return None"})
    assert first.status_code == 200
    assert client.post(path, json={"source": "again"}).status_code == 409
    with store.transaction() as db:
        db.execute("UPDATE jobs SET status='error' WHERE id=?", (first.json()["id"],))
    assert client.post(path, json={"source": "again"}).status_code == 429


def test_expiry_while_browser_absent_and_late_finalize(environment):
    client, worker, store = environment
    r = start(client)
    client.patch(
        f"/api/rounds/{r['id']}/draft",
        json={"source": "def get_note(*args): return None", "revision": 0},
    )
    with store.transaction() as db:
        db.execute("UPDATE rounds SET deadline=? WHERE id=?", (time.time() - 1, r["id"]))
    # Worker heartbeat expires the round without any browser request.
    worker.heartbeat()
    with store.connect() as db:
        assert (
            db.execute("SELECT source FROM submissions WHERE side='human'").fetchone()[0]
            == "def get_note(*args): return None"
        )
    response = client.post(
        f"/api/rounds/{r['id']}/finalize",
        json={"source": "late replacement", "revision": 1, "idempotency_key": "late"},
    )
    assert response.status_code == 409
    final = finish_work(worker, store, r["id"])
    assert final["state"] == "unrated"


def test_provider_failure_with_valid_personal_grade(environment, monkeypatch):
    client, worker, store = environment
    monkeypatch.setattr("patch_duel.api.model_ready", lambda _: (True, "Ready", "synthetic-digest"))

    def failed(*args):
        raise OpponentUnavailable("provider_test_failure")

    monkeypatch.setattr("patch_duel.worker.generate", failed)
    r = start(client, mode="live")
    source = (ROOT / "evaluator/reference/notes.py").read_text()
    client.post(
        f"/api/rounds/{r['id']}/finalize",
        json={"source": source, "revision": 0, "idempotency_key": "lock"},
    )
    final = finish_work(worker, store, r["id"])
    assert final["state"] == "unrated"
    result = client.get(f"/api/rounds/{r['id']}").json()
    assert result["winner"] is None
    assert result["opponent_error"] == "provider_test_failure"
    assert result["human"]["evaluation"]["result"]["total"] == 100


def test_interrupted_generation_never_retried_and_grading_lease_recovered(environment):
    client, worker, store = environment
    r = start(client)
    with store.transaction() as db:
        generation = db.execute("SELECT id FROM jobs WHERE kind='generate'").fetchone()[0]
        db.execute(
            "UPDATE jobs SET status='running',owner='dead-worker',attempts=1,lease_until=0 WHERE id=?",
            (generation,),
        )
        jid = queue(db, r["id"], "public", "human", "def get_note(*args): return None")
        db.execute(
            "UPDATE jobs SET status='running',owner='dead-worker',attempts=1,lease_until=0 WHERE id=?",
            (jid,),
        )
    worker.heartbeat()
    with store.connect() as db:
        assert (
            db.execute("SELECT status FROM jobs WHERE id=?", (generation,)).fetchone()[0] == "error"
        )
        assert db.execute("SELECT status FROM jobs WHERE id=?", (jid,)).fetchone()[0] == "pending"
        assert (
            db.execute("SELECT opponent_error FROM rounds").fetchone()[0]
            == "generation_interrupted"
        )


def test_slow_model_does_not_block_public_or_expiry(environment, monkeypatch):
    client, worker, store = environment
    gate = threading.Event()
    monkeypatch.setattr("patch_duel.api.model_ready", lambda _: (True, "Ready", "digest"))

    def slow(*args):
        assert gate.wait(20)
        raise OpponentUnavailable("controlled_slow_provider")

    monkeypatch.setattr("patch_duel.worker.generate", slow)
    r = start(client, mode="live")
    public = client.post(
        f"/api/rounds/{r['id']}/public-tests", json={"source": "def get_note(*args): return None"}
    ).json()
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            worker.tick()
            result = client.get(f"/api/evaluations/{public['id']}").json()
            if result["status"] == "done":
                assert result["result"]["security_passed"] == 3
                break
            time.sleep(0.1)
        else:
            pytest.fail("Slow model blocked public grading")
        with store.transaction() as db:
            db.execute("UPDATE rounds SET deadline=? WHERE id=?", (time.time() - 1, r["id"]))
        worker.heartbeat()
        assert client.get(f"/api/rounds/{r['id']}").json()["human_locked"]
    finally:
        gate.set()


def test_global_container_slots_are_transactionally_bounded(environment):
    client, worker, store = environment
    r = start(client)
    with store.transaction() as db:
        for _ in range(3):
            queue(db, r["id"], "public", "human", "def get_note(*args): return None")
    assert worker.claim(False) is not None
    assert worker.claim(False) is not None
    assert worker.claim(False) is None
