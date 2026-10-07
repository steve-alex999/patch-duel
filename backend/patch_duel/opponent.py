"""One bounded native chat request; no tools, grader access, or automatic model pulls."""

import json
import time

import httpx

from challenges.catalog import challenge
from patch_duel.schemas import ModelPatch

PROMPT_VERSION = "1"
SETTINGS = {"temperature": 0, "num_predict": 4096}
MAX_RESPONSE = 131072


class OpponentUnavailable(RuntimeError):
    pass


def read_json(url, *, method="GET", body=None, timeout=2):
    with httpx.Client(trust_env=False, timeout=timeout, follow_redirects=False) as client:
        with client.stream(method, url, json=body) as response:
            response.raise_for_status()
            data = bytearray()
            for chunk in response.iter_bytes():
                data.extend(chunk)
                if len(data) > MAX_RESPONSE:
                    raise OpponentUnavailable("provider_response_too_large")
            return json.loads(data)


def model_ready(settings):
    if not settings.model:
        return False, "Select an installed local model in .env (PATCH_DUEL_MODEL).", None
    try:
        settings.validate_model_url()
        tags = read_json(settings.ollama_url.rstrip("/") + "/api/tags")
        model = next((m for m in tags.get("models", []) if m.get("name") == settings.model), None)
        if model is None:
            return (
                False,
                "Selected model is not installed in Ollama. No model is downloaded automatically.",
                None,
            )
        if (
            settings.model.endswith(":cloud")
            or model.get("remote_host")
            or model.get("remote_model")
        ):
            return False, "Cloud models are outside this local MVP.", None
        # Ollama exposes cloud-backed model metadata in /api/show as well as tags.
        details = read_json(
            settings.ollama_url.rstrip("/") + "/api/show",
            method="POST",
            body={"model": settings.model},
        )
        if details.get("remote_host") or details.get("remote_model"):
            return False, "Select a fully local installed model.", None
        return True, "Ready", model.get("digest")
    except (httpx.HTTPError, ValueError, KeyError, OpponentUnavailable):
        return False, "Local Ollama unavailable or selected model metadata invalid.", None


def prompt(key, public=None):
    public = public or challenge(key)
    return (
        "Repair exactly one Python file using only the standard library. Return JSON matching "
        "the supplied schema: source is the entire replacement file, explanation is brief. "
        "You get one attempt and no tools. Preserve all documented legitimate behavior.\n\n"
        + public["contract"]
        + "\nSTARTER submission.py:\n"
        + public["starter"]
        + "\nPUBLIC FIXTURE AND TESTS:\n"
        + json.dumps(public["public"], ensure_ascii=False)
    )


def generate(settings, key, deadline, public=None):
    settings.validate_model_url()
    remaining = deadline - time.time()
    if remaining <= 0:
        raise OpponentUnavailable("deadline_missed")
    started = time.time()
    body = {
        "model": settings.model,
        "stream": False,
        "format": ModelPatch.model_json_schema(),
        "options": SETTINGS,
        "messages": [{"role": "user", "content": prompt(key, public)}],
    }
    try:
        # HTTPX timeouts bound individual network phases; the worker separately enforces the
        # original receipt deadline and never accepts a late response.
        response = read_json(
            settings.ollama_url.rstrip("/") + "/api/chat",
            method="POST",
            body=body,
            timeout=min(remaining, 300),
        )
        received = time.time()
        if received >= deadline:
            raise OpponentUnavailable("deadline_missed")
        if not response.get("done", False):
            raise OpponentUnavailable("provider_incomplete_response")
        patch = ModelPatch.model_validate_json(response["message"]["content"])
        return (
            patch,
            received,
            {
                "prompt_version": PROMPT_VERSION,
                "settings": SETTINGS,
                "generation_duration": received - started,
            },
        )
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise OpponentUnavailable("provider_error_or_invalid_response") from exc
