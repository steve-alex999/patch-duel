import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]
from patch_duel.config import Settings  # noqa: E402
from patch_duel.opponent import model_ready  # noqa: E402

from evaluator.judge import runtime_ready  # noqa: E402


def main():
    failed = False
    python = sys.version_info[:2] == (3, 12)
    print(f"{'OK' if python else 'MISSING'} Python: {sys.version.split()[0]} (requires 3.12)")
    failed |= not python
    try:
        node = subprocess.check_output(["node", "--version"], text=True).strip()
        ready = node.startswith("v24.")
    except (OSError, subprocess.CalledProcessError):
        node, ready = "not found", False
    print(f"{'OK' if ready else 'MISSING'} Node: {node} (requires 24 LTS)")
    failed |= not ready
    for module in ("fastapi", "httpx", "pytest", "ruff"):
        ready = importlib.util.find_spec(module) is not None
        failed |= not ready
        print(f"{'OK' if ready else 'MISSING'} Python dependency: {module}")
    ready, detail = runtime_ready()
    failed |= not ready
    print(f"{'OK' if ready else 'MISSING'} Evaluator: {detail}")
    settings = Settings()
    ready, detail, _ = model_ready(settings)
    print(f"{'OK' if ready else 'OPTIONAL'} Live opponent: {detail}")
    print("Browser tests require Playwright Chromium or PATCH_DUEL_BROWSER=/path/to/chromium.")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
