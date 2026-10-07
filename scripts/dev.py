"""Start only our three loopback services; never take over an occupied port."""

import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from patch_duel.config import Settings  # noqa: E402


def main():
    settings = Settings()
    locks = []
    try:
        for port in (settings.api_port, settings.ui_port):
            sock = socket.socket()
            sock.bind(("127.0.0.1", port))
            locks.append(sock)
    except OSError:
        sys.exit("A configured port is already occupied. Stop your existing services or edit .env.")
    finally:
        for sock in locks:
            sock.close()
    environment = {**os.environ, "PYTHONPATH": str(ROOT / "backend") + os.pathsep + str(ROOT)}
    commands = [
        (
            [
                sys.executable,
                "-m",
                "uvicorn",
                "patch_duel.api:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(settings.api_port),
            ],
            ROOT,
        ),
        ([sys.executable, "-m", "patch_duel.worker"], ROOT),
        (["npm", "run", "dev"], ROOT / "frontend"),
    ]
    processes = []
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, stop)
    try:
        for command, directory in commands:
            processes.append(
                subprocess.Popen(command, cwd=directory, env=environment, start_new_session=True)
            )
        print(
            f"Patch Duel: http://127.0.0.1:{settings.ui_port} — Ctrl-C stops all three services",
            flush=True,
        )
        while not stopping:
            for process in processes:
                if process.poll() is not None:
                    sys.exit(
                        f"A service exited ({process.returncode}); stopping the other services."
                    )
            time.sleep(0.25)
    finally:
        for process in processes:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
        for process in processes:
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()


if __name__ == "__main__":
    main()
