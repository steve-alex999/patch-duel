"""Host-side judge. Only observed outputs cross the candidate boundary."""

import hashlib
import json
import os
import selectors
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

from evaluator.cases import FUNCTIONS, build_fixtures, private_suite, public_suite, resolve_args

IMAGE = "patch-duel-runner:1"
MAX_SOURCE = 32768
MAX_OUTPUT = 65536
_ACTIVE: set[str] = set()
_LOCK = threading.Lock()


class EvaluationUnavailable(RuntimeError):
    pass


class CandidateFailure(RuntimeError):
    pass


def runtime_ready() -> tuple[bool, str]:
    try:
        result = subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True, timeout=5
        )
        if result.returncode:
            return False, "Docker daemon unavailable. Start Docker and check docker info."
        result = subprocess.run(
            ["docker", "image", "inspect", IMAGE], capture_output=True, timeout=5
        )
        if result.returncode:
            return False, f"Runner image {IMAGE} missing or unavailable. Run make setup."
        return True, "Ready"
    except (OSError, subprocess.TimeoutExpired):
        return False, "Docker CLI/daemon unavailable"


def remove_container(name: str) -> None:
    try:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired):
        pass  # Subsequent jobs use unique names; shutdown also attempts cleanup.


def cleanup() -> None:
    with _LOCK:
        names = list(_ACTIVE)
    for name in names:
        remove_container(name)


def exact(actual, expected) -> bool:
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            exact(actual[k], v) for k, v in expected.items()
        )
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(exact(a, b) for a, b in zip(actual, expected))
    return actual == expected


def score(cases: list[dict], private: bool) -> dict:
    security = sum(c["passed"] for c in cases if c["category"] == "security")
    functional = sum(c["passed"] for c in cases if c["category"] == "functional")
    sn = sum(c["category"] == "security" for c in cases)
    fn = len(cases) - sn
    return {
        "security_passed": security,
        "security_total": sn,
        "functional_passed": functional,
        "functional_total": fn,
        "security_points": security * 5 if private else None,
        "functionality_points": functional * 5 if private else None,
        "total": (security + functional) * 5 if private else None,
        "qualifies": bool(private and security == 12 and functional == 8),
        "cases": cases,
    }


class Protocol:
    def __init__(self, process):
        self.process = process
        self.selector = selectors.DefaultSelector()
        for stream in (process.stdout, process.stderr):
            os.set_blocking(stream.fileno(), False)
            self.selector.register(stream, selectors.EVENT_READ)
        self.buffer = b""
        self.output_bytes = 0
        self.stderr_tail = b""

    def response(self, deadline: float, cancellation: threading.Event | None = None) -> dict:
        while True:
            if cancellation is not None and cancellation.is_set():
                raise EvaluationUnavailable("Evaluation interrupted by worker shutdown")
            if b"\n" in self.buffer:
                line, self.buffer = self.buffer.split(b"\n", 1)
                try:
                    value = json.loads(line)
                except (ValueError, UnicodeError) as exc:
                    raise CandidateFailure(
                        "Malformed runner output / stdout protocol violation"
                    ) from exc
                if type(value) is not dict:
                    raise CandidateFailure("Malformed response")
                return value
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CandidateFailure("Time limit exceeded")
            events = self.selector.select(min(remaining, 0.05))
            for key, _ in events:
                data = os.read(key.fileobj.fileno(), 8192)
                if not data:
                    self.selector.unregister(key.fileobj)
                    continue
                self.output_bytes += len(data)
                if self.output_bytes > MAX_OUTPUT:
                    raise CandidateFailure("Combined stdout/stderr exceeded 64 KiB")
                if key.fileobj is self.process.stdout:
                    self.buffer += data
                else:
                    self.stderr_tail = (self.stderr_tail + data)[-2048:]
            if not self.selector.get_map():
                raise CandidateFailure("Candidate terminated before replying")

    def close(self):
        self.selector.close()


def evaluate(
    key: str,
    source: str,
    seed: int,
    private: bool = True,
    job_id: str | None = None,
    public_material: dict | None = None,
    cancellation: threading.Event | None = None,
) -> dict:
    if len(source.encode("utf-8")) > MAX_SOURCE:
        raise ValueError("Source exceeds 32 KiB")
    ready, detail = runtime_ready()
    if not ready:
        raise EvaluationUnavailable(detail)
    suite = (
        private_suite(key, seed)
        if private
        else (public_material["public"] if public_material else public_suite(key))
    )
    name = "patch-duel-job-" + (job_id or uuid.uuid4().hex)
    if not all(c.isalnum() or c == "-" for c in name):
        raise ValueError("Invalid trusted job ID")
    remove_container(name)  # Recovered leased jobs cannot leave a duplicate container.
    rows = []
    termination = None
    with tempfile.TemporaryDirectory(prefix="patch-duel-") as temporary:
        folder = Path(temporary)
        build_fixtures(folder, suite["fixture"])
        (folder / "submission.py").write_text(source, encoding="utf-8")
        (folder / "submission.py").chmod(0o644)
        command = [
            "docker",
            "run",
            "--name",
            name,
            "--interactive",
            "--network",
            "none",
            "--user",
            "65534:65534",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=16m",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--memory",
            "256m",
            "--memory-swap",
            "256m",
            "--cpus",
            "1",
            "--pids-limit",
            "64",
            "--mount",
            f"type=bind,src={folder},dst=/job,readonly",
            IMAGE,
        ]
        started = time.monotonic()
        with _LOCK:
            _ACTIVE.add(name)
        process = None
        protocol = None
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,
            )
            protocol = Protocol(process)
            try:
                if protocol.response(time.monotonic() + 15, cancellation) != {"id": "ready"}:
                    raise EvaluationUnavailable("Fixed harness failed its startup protocol")
            except CandidateFailure as exc:
                raise EvaluationUnavailable(
                    "Docker/harness startup failed: "
                    + protocol.stderr_tail.decode(errors="replace")[:500]
                ) from exc
            runtime_started = time.monotonic()
            for i, c in enumerate(suite["cases"]):
                row = {
                    "category": c["category"],
                    "name": c["name"],
                    "passed": False,
                    "reason": termination,
                    "input": c["args"],
                    "expected": c["expected"],
                }
                if termination is None:
                    try:
                        request = {
                            "id": str(i),
                            "function": FUNCTIONS[key],
                            "args": resolve_args(c["args"]),
                        }
                        process.stdin.write((json.dumps(request) + "\n").encode())
                        response = protocol.response(
                            min(runtime_started + 20, time.monotonic() + 2), cancellation
                        )
                        if response.get("id") == "init" and "error" in response:
                            raise CandidateFailure(
                                "Module initialization: " + str(response["error"])[:80]
                            )
                        if response.get("id") != str(i) or set(response) not in (
                            {"id", "value"},
                            {"id", "error"},
                        ):
                            raise CandidateFailure("Runner protocol violation")
                        if "error" in response:
                            row["reason"] = "Candidate exception: " + str(response["error"])[:80]
                        else:
                            row["passed"] = exact(response["value"], c["expected"])
                            row["reason"] = (
                                None if row["passed"] else "Return value differs from contract"
                            )
                            row["actual"] = response["value"]
                    except (CandidateFailure, BrokenPipeError, OSError) as exc:
                        termination = str(exc)[:200] or "Candidate terminated"
                        row["reason"] = termination
                rows.append(row)
            # Docker CLI/setup failure is distinct from a container terminating itself.
            if termination and not any(
                "actual" in r or (r["reason"] or "").startswith("Candidate exception") for r in rows
            ):
                inspection = subprocess.run(
                    ["docker", "inspect", "--format", "{{json .State}}", name],
                    capture_output=True,
                    timeout=5,
                )
                if inspection.returncode:
                    raise EvaluationUnavailable(
                        "Docker could not create the candidate container: "
                        + protocol.stderr_tail.decode(errors="replace")[:500]
                    )
                state = json.loads(inspection.stdout)
                if state.get("Error"):
                    raise EvaluationUnavailable("Docker runtime failed to start the fixed harness")
        except OSError as exc:
            raise EvaluationUnavailable("Docker dispatch failed") from exc
        except subprocess.TimeoutExpired as exc:
            raise EvaluationUnavailable("Docker runtime inspection timed out") from exc
        finally:
            remove_container(name)
            if process is not None:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=5)
                for stream in (process.stdin, process.stdout, process.stderr):
                    stream.close()
            if protocol:
                protocol.close()
            with _LOCK:
                _ACTIVE.discard(name)
    return {
        **score(rows, private),
        "source_hash": hashlib.sha256(source.encode()).hexdigest(),
        "version": "1",
        "duration": round(time.monotonic() - started, 3),
        "termination": termination,
    }
