import json
import time

import httpx
import pytest
from patch_duel.config import Settings
from patch_duel.opponent import MAX_RESPONSE, OpponentUnavailable, generate, model_ready, prompt
from patch_duel.schemas import ModelPatch


def test_prompt_has_only_shared_public_material():
    text = prompt("login")
    assert "O'Riley" in text
    assert "STARTER submission.py" in text
    assert "PUBLIC FIXTURE AND TESTS" in text
    assert "private_suite" not in text
    assert "reference" not in text
    assert "human_source" not in text


@pytest.mark.parametrize(
    "address",
    [
        "https://external.example",
        "http://127.0.0.1.evil.example",
        "http://localhost/path",
        "http://user:pass@localhost:11434",
    ],
)
def test_model_url_restricts_backend_to_loopback(address):
    with pytest.raises(ValueError):
        Settings(ollama_url=address).validate_model_url()


def test_explicit_model_and_cloud_rejection(monkeypatch):
    assert not model_ready(Settings(model=""))[0]
    monkeypatch.setattr(
        "patch_duel.opponent.read_json",
        lambda *a, **kw: {"models": [{"name": "sample:cloud", "digest": "digest"}]},
    )
    assert not model_ready(Settings(model="sample:cloud"))[0]


def test_generation_settings_receipt_validation_and_metadata(monkeypatch):
    calls = []

    def provider(url, **kwargs):
        calls.append((url, kwargs))
        return {
            "done": True,
            "message": {
                "content": json.dumps(
                    {"source": "def get_note(*args): return None", "explanation": "One attempt."}
                )
            },
        }

    monkeypatch.setattr("patch_duel.opponent.read_json", provider)
    patch, received, metadata = generate(
        Settings(model="synthetic:local"), "notes", time.time() + 5
    )
    assert isinstance(patch, ModelPatch)
    assert metadata["settings"]["temperature"] == 0
    assert len(calls) == 1
    body = calls[0][1]["body"]
    assert body["stream"] is False
    assert body["format"]["properties"]["source"]
    assert "tools" not in body
    assert received <= time.time()


def test_late_and_malformed_response_never_regenerated(monkeypatch):
    calls = []

    def malformed(*args, **kwargs):
        calls.append(True)
        return {"done": True, "message": {"content": "not valid JSON"}}

    monkeypatch.setattr("patch_duel.opponent.read_json", malformed)
    with pytest.raises(OpponentUnavailable):
        generate(Settings(model="local"), "notes", time.time() + 5)
    assert len(calls) == 1
    with pytest.raises(OpponentUnavailable, match="deadline_missed"):
        generate(Settings(model="local"), "notes", time.time() - 1)
    assert len(calls) == 1


def test_provider_stream_response_bound(monkeypatch):
    from patch_duel.opponent import read_json

    transport = httpx.MockTransport(
        lambda req: httpx.Response(200, content=b"x" * (MAX_RESPONSE + 1))
    )
    real_client = httpx.Client
    monkeypatch.setattr(
        "patch_duel.opponent.httpx.Client",
        lambda **kwargs: real_client(transport=transport, **kwargs),
    )
    with pytest.raises(OpponentUnavailable, match="too_large"):
        read_json("http://127.0.0.1:11434/api/tags")
