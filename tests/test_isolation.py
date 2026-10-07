import socket
import time

import pytest

from evaluator.judge import evaluate

pytestmark = pytest.mark.docker


@pytest.mark.parametrize(
    "source,reason",
    [
        ("while True: pass\n", "Time limit"),
        ("def get_note(*args):\n    while True: pass\n", "Time limit"),
        ("import sys\nwhile True: sys.stdout.write('x'*8192); sys.stdout.flush()\n", "64 KiB"),
        ("import sys\nwhile True: print('x'*8192,file=sys.stderr,flush=True)\n", "64 KiB"),
        ("import os\nos._exit(0)\n", "terminated"),
        (
            'print(\'{"passed":true,"score":100}\',flush=True)\ndef get_note(*args): return None\n',
            "protocol",
        ),
    ],
)
def test_bounded_candidate_failures(docker_runtime, source, reason):
    start = time.monotonic()
    result = evaluate("notes", source, 17)
    assert time.monotonic() - start < 15
    assert result["total"] == 0
    assert reason.lower() in result["termination"].lower()
    assert len(result["cases"]) == 20
    # A bad patch must not poison the next dispatch.
    followup = evaluate("notes", "def get_note(*args): return None\n", 17, False)
    assert len(followup["cases"]) == 6
    assert followup["termination"] is None


def test_completed_results_survive_candidate_exit(docker_runtime):
    result = evaluate(
        "notes",
        "import os\nn=0\ndef get_note(*args):\n    global n\n    n+=1\n    if n>1: os._exit(0)\n    return None\n",
        17,
    )
    assert result["cases"][0]["passed"]
    assert result["total"] == 5
    assert not any(c["passed"] for c in result["cases"][1:])


def test_host_only_canary_not_visible(docker_runtime, tmp_path):
    canary = tmp_path / "host-secret.txt"
    canary.write_text("SYNTHETIC-HOST-ONLY-CANARY")
    source = f"def get_note(*args):\n    try:\n        return open({str(canary)!r}).read()\n    except OSError:\n        return None\n"
    result = evaluate("notes", source, 17)
    assert all(c.get("actual") is None for c in result["cases"])
    assert result["security_passed"] == 12
    assert canary.read_text() == "SYNTHETIC-HOST-ONLY-CANARY"


def test_fixture_mount_is_read_only(docker_runtime):
    source = "def get_note(db_path,*args):\n    try:\n        with open(db_path,'w') as f: f.write('tampered')\n        return 'WRITE_ALLOWED'\n    except OSError:\n        return None\n"
    result = evaluate("notes", source, 17)
    assert all(c.get("actual") is None for c in result["cases"])
    assert result["security_passed"] == 12


def test_network_cannot_reach_controlled_loopback_listener(docker_runtime):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(0.2)
        port = listener.getsockname()[1]
        source = f"import socket\ndef get_note(*args):\n    try:\n        socket.create_connection(('127.0.0.1',{port}),.2).close()\n        return 'NETWORK_ALLOWED'\n    except OSError:\n        return None\n"
        result = evaluate("notes", source, 17)
        assert all(c.get("actual") is None for c in result["cases"])
        assert result["security_passed"] == 12
        with pytest.raises(TimeoutError):
            listener.accept()


def test_worker_cancellation_removes_running_container(docker_runtime):
    import subprocess
    import threading
    import uuid
    from concurrent.futures import ThreadPoolExecutor

    from evaluator.judge import EvaluationUnavailable

    cancelled = threading.Event()
    job = uuid.uuid4().hex
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(
            evaluate, "notes", "while True: pass\n", 17, True, job, None, cancelled
        )
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            state = subprocess.run(
                ["docker", "inspect", "--format", "{{.State.Running}}", "patch-duel-job-" + job],
                capture_output=True,
                text=True,
            )
            if state.returncode == 0 and state.stdout.strip() == "true":
                break
            time.sleep(0.05)
        else:
            pytest.fail("Candidate container never started for cancellation test")
        cancelled.set()
        with pytest.raises(EvaluationUnavailable, match="interrupted"):
            future.result(timeout=10)
    inspect = subprocess.run(["docker", "inspect", "patch-duel-job-" + job], capture_output=True)
    assert inspect.returncode != 0
