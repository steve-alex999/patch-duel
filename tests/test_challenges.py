from pathlib import Path

import pytest

from challenges.catalog import challenge
from evaluator.cases import FUNCTIONS, private_suite
from evaluator.judge import evaluate, runtime_ready

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def docker_runtime():
    ready, detail = runtime_ready()
    if not ready:
        pytest.fail("Docker-dependent tests NOT RUN: " + detail)


@pytest.mark.parametrize("key", FUNCTIONS)
def test_documented_case_counts_and_seed(key):
    public = challenge(key)["public"]["cases"]
    assert len(public) == 6
    assert sum(c["category"] == "security" for c in public) == 3
    assert private_suite(key, 42) == private_suite(key, 42)
    assert private_suite(key, 42) != private_suite(key, 43)
    for seed in (17, 42, 2026):
        cases = private_suite(key, seed)["cases"]
        assert len(cases) == 20
        assert sum(c["category"] == "security" for c in cases) == 12


@pytest.mark.docker
@pytest.mark.parametrize("key", FUNCTIONS)
@pytest.mark.parametrize("seed", [17, 42, 2026])
def test_reference_passes_real_private_runner(docker_runtime, key, seed):
    result = evaluate(key, (ROOT / "evaluator/reference" / (key + ".py")).read_text(), seed)
    assert result["total"] == 100, result
    assert result["qualifies"]
    assert result["termination"] is None


@pytest.mark.docker
@pytest.mark.parametrize("key", FUNCTIONS)
def test_starter_has_concrete_attack_and_ordinary_success(docker_runtime, key):
    result = evaluate(key, (ROOT / "challenges" / key / "starter.py").read_text(), 17)
    security = [c for c in result["cases"] if c["category"] == "security"]
    functional = [c for c in result["cases"] if c["category"] == "functional"]
    assert any(not c["passed"] and "actual" in c for c in security), result
    assert functional[0]["passed"], result
    assert not result["qualifies"]
    if key == "login":
        assert not next(c for c in functional if c["name"] == "Apostrophes")["passed"]


@pytest.mark.docker
@pytest.mark.parametrize("key", FUNCTIONS)
def test_deny_all_cannot_win(docker_runtime, key):
    result = evaluate(
        key,
        f"def {FUNCTIONS[key]}(*args):\n    return "
        + ("{'status':'blocked'}" if key == "files" else "None")
        + "\n",
        17,
    )
    assert result["security_passed"] == 12
    assert result["functional_passed"] < 8
    assert not result["qualifies"]


@pytest.mark.docker
@pytest.mark.parametrize("key", FUNCTIONS)
def test_plausible_incomplete_patch_fails_boundary(docker_runtime, key):
    if key == "login":
        reference = (ROOT / "evaluator/reference/login.py").read_text()
        source = reference.replace(
            "if not isinstance(username, str) or not isinstance(password, str):",
            'if not isinstance(username, str) or not isinstance(password, str) or "\\\'" in username or "\\\'" in password:',
        )
        target = "Apostrophes"
    elif key == "files":
        source = (ROOT / "evaluator/practice/files.py").read_text()
        target = "Sibling prefix"
    else:
        source = (
            (ROOT / "evaluator/reference/notes.py")
            .read_text()
            .replace("(note_id, current_user_id)", "(note_id, 1)")
        )
        target = "Owner 1"
    result = evaluate(key, source, 17)
    assert not next(c for c in result["cases"] if c["name"] == target)["passed"], result
    assert not result["qualifies"]


@pytest.mark.docker
@pytest.mark.parametrize("key", FUNCTIONS)
def test_repeatable_contestant_grades(docker_runtime, key):
    source = (ROOT / "evaluator/practice" / (key + ".py")).read_text()
    first = evaluate(key, source, 42)
    second = evaluate(key, source, 42)
    assert first["cases"] == second["cases"]
    assert first["total"] == second["total"]
    assert first["source_hash"] == second["source_hash"]


@pytest.mark.docker
@pytest.mark.parametrize("key", FUNCTIONS)
def test_reference_passes_public_examples(docker_runtime, key):
    result = evaluate(key, (ROOT / "evaluator/reference" / (key + ".py")).read_text(), 0, False)
    assert all(c["passed"] for c in result["cases"])
    assert len(result["cases"]) == 6
    assert result["total"] is None
