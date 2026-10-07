"""Only public material. Private suites and solutions live in evaluator/."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IDS = ("login", "files", "notes")


def catalogue() -> list[dict]:
    return [json.loads((ROOT / key / "metadata.json").read_text()) for key in IDS]


def challenge(key: str) -> dict:
    if key not in IDS:
        raise KeyError(key)
    directory = ROOT / key
    return {
        **json.loads((directory / "metadata.json").read_text()),
        "contract": (directory / "brief.md").read_text(),
        "starter": (directory / "starter.py").read_text(),
        "public": json.loads((directory / "public.json").read_text()),
    }
