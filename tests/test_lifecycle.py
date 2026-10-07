import hashlib
import json
import time

import pytest
from patch_duel.db import Store
from patch_duel.lifecycle import accept_opponent, freeze, opponent_error, settle, view

from evaluator.judge import exact, score


def make_round(db, source="last saved draft", deadline=None, mode="practice"):
    now = time.time()
    db.execute(
        "INSERT INTO rounds(id,session,create_key,challenge,version,seed,mode,created,deadline,draft) VALUES('r','s','k','notes','1',17,?,?,?,?)",
        (mode, now - 300, deadline or now + 300, source),
    )
    return db.execute("SELECT * FROM rounds WHERE id='r'").fetchone()


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "test.sqlite3")


def completed_result(db, side, qualifies=True):
    job = db.execute("SELECT * FROM jobs WHERE side=? AND kind='final'", (side,)).fetchone()
    value = {"qualifies": qualifies, "total": 100 if qualifies else 60}
    db.execute(
        "INSERT INTO evaluation_results VALUES(?,?,?)", (job["id"], json.dumps(value), time.time())
    )
    db.execute("UPDATE jobs SET status='done' WHERE id=?", (job["id"],))


def test_score_eligibility_and_strict_schema():
    cases = [{"category": "security", "passed": True}] * 12 + [
        {"category": "functional", "passed": True}
    ] * 8
    assert score(cases, True)["total"] == 100
    assert score(cases, True)["qualifies"]
    cases[-1] = {"category": "functional", "passed": False}
    assert score(cases, True)["total"] == 95
    assert not score(cases, True)["qualifies"]
    assert not exact({"id": True}, {"id": 1})
    assert not exact({"status": "blocked", "extra": 1}, {"status": "blocked"})


def test_expiry_without_browser_is_idempotent_and_recovers(store):
    with store.transaction() as db:
        row = make_round(db, deadline=time.time() - 1)
        settle(db)
        settle(db)
        submission = db.execute("SELECT * FROM submissions WHERE side='human'").fetchone()
        assert submission["source"] == row["draft"]
        assert submission["hash"] == hashlib.sha256(row["draft"].encode()).hexdigest()
        assert db.execute("SELECT count(*) FROM jobs WHERE side='human'").fetchone()[0] == 1
        assert db.execute("SELECT opponent_error FROM rounds").fetchone()[0] == "deadline_missed"
    restarted = Store(store.path)
    with restarted.transaction() as db:
        settle(db)
        assert db.execute("SELECT count(*) FROM submissions").fetchone()[0] == 1


@pytest.mark.parametrize(
    "human,opponent,winner",
    [
        (True, True, "draw"),
        (True, False, "human"),
        (False, True, "opponent"),
        (False, False, "none"),
    ],
)
def test_all_winner_rules(store, human, opponent, winner):
    with store.transaction() as db:
        row = make_round(db)
        accept_opponent(db, row, "def get_note(*args):return None", None, {}, time.time())
        freeze(db, row, "current editor", "lock-key")
        completed_result(db, "human", human)
        completed_result(db, "opponent", opponent)
        settle(db)
        snapshot = view(db, db.execute("SELECT * FROM rounds").fetchone())
        assert snapshot["state"] == "completed"
        assert snapshot["winner"] == winner


def test_late_opponent_cannot_replace_source(store):
    with store.transaction() as db:
        row = make_round(db)
        assert not accept_opponent(db, row, "late", None, {}, row["deadline"])
        assert db.execute("SELECT count(*) FROM submissions").fetchone()[0] == 0
        assert db.execute("SELECT opponent_error FROM rounds").fetchone()[0] == "deadline_missed"


def test_active_response_redacts_opponent_and_seed(store):
    with store.transaction() as db:
        row = make_round(db)
        accept_opponent(db, row, "PRIVATE_OPPONENT_SOURCE", "hidden", {}, time.time())
        snapshot = view(db, db.execute("SELECT * FROM rounds").fetchone())
        encoded = json.dumps(snapshot)
        assert "PRIVATE_OPPONENT_SOURCE" not in encoded
        assert "hidden" not in encoded
        assert "seed" not in snapshot
        assert snapshot["opponent_status"] == "patch_ready"


def test_early_submission_preserves_opponent_deadline(store):
    with store.transaction() as db:
        row = make_round(db)
        freeze(db, row, "current contents", "key")
        settle(db)
        after = db.execute("SELECT * FROM rounds").fetchone()
        assert after["deadline"] == row["deadline"]
        assert after["opponent_status"] == "thinking"
        freeze(db, after, "second patch", "second-key")
        assert db.execute("SELECT count(*) FROM submissions").fetchone()[0] == 1
        assert db.execute("SELECT source FROM submissions").fetchone()[0] == "current contents"


def test_provider_error_is_unrated_not_loss(store):
    with store.transaction() as db:
        row = make_round(db, mode="live")
        freeze(db, row)
        opponent_error(db, "r", "provider_error")
        completed_result(db, "human")
        settle(db)
        assert db.execute("SELECT state FROM rounds").fetchone()[0] == "unrated"
        assert view(db, db.execute("SELECT * FROM rounds").fetchone()).get("winner") is None


def test_infrastructure_error_not_zero_score(store):
    with store.transaction() as db:
        row = make_round(db)
        freeze(db, row)
        db.execute("UPDATE jobs SET status='error',error='Evaluation unavailable'")
        settle(db)
        snapshot = view(db, db.execute("SELECT * FROM rounds").fetchone())
        assert snapshot["state"] == "evaluation_error"
        assert snapshot["human"]["evaluation"]["result"] is None
        assert snapshot.get("winner") is None


def test_terminal_opponent_error_cannot_be_replaced(store):
    with store.transaction() as db:
        row = make_round(db)
        opponent_error(db, "r", "deadline_missed")
        assert not accept_opponent(db, row, "late override", None, {}, row["created"] + 1)
        assert db.execute("SELECT count(*) FROM submissions").fetchone()[0] == 0


def test_round_public_material_is_frozen(store):
    from challenges.catalog import challenge

    with store.transaction() as db:
        make_round(db)
        snapshot = challenge("notes")
        snapshot["contract"] = "Original versioned contract"
        db.execute("UPDATE rounds SET challenge_snapshot=?", (json.dumps(snapshot),))
        assert (
            view(db, db.execute("SELECT * FROM rounds").fetchone())["brief"]["contract"]
            == "Original versioned contract"
        )
