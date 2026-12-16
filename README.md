# Patch Duel

**Fix the bug. Keep the app working. See whether you can beat an AI.**

**No Docker? [Try three drills in your browser](https://patch-duel.netlify.app).** They're free with no sign-up, and cover the same three bug types as this game. There's also a paid set with nine more.

A local coding game: repair one vulnerable Python function in five minutes, then compare your patch with an independent opponent. A trusted Docker judge grades both against the same seeded suite. Denying everything blocks attacks but cannot win.

![Challenge selection](docs/screenshots/selection-1440.png)

## Run it locally

Prerequisites: **Python 3.12**, **Node.js 24 LTS**, **uv**, and a running **Docker** daemon with Linux containers. Install these separately. Setup does not install system software, download models, or deploy anything.

If you have uv but need Python 3.12, run `uv python install 3.12` first. Setup selects an installed 3.12 interpreter explicitly, so your default `python3` can remain a different version.

```sh
make setup       # frozen Python/Node installs and runner image build
make doctor      # read-only prerequisite checks
make dev         # UI + API + trusted worker; Ctrl-C stops them
```

Open `http://127.0.0.1:5173` on your machine. The API binds to `127.0.0.1:8000`. Occupied ports cause startup to stop; no existing service is taken over. Each task already has an isolated workspace; use this checkout without creating a Git worktree.

Practice works offline after dependencies and the image have been installed. Monaco and its worker are bundled locally. Docker remains mandatory; there is no unsandboxed fallback.

Optional: copy `.env.example` to `.env` **only if `.env` does not already exist**. Defaults use practice mode, `.data/`, and the ports above. You can change loopback ports and the data directory there. Keep `.env` and `.data` private and out of Git. The worker, API, and Vite read the same configuration. Restart `make dev` after editing it.

## Play

Choose Login Lockdown (SQL injection), File Fortress (path traversal), or Notes Vault (object ownership). Inspect the mission, six public examples, and invented fixtures. Edit `submission.py` in Monaco, run public tests as often as the rate limit permits, and lock one final patch.

Autosave shows saved/saving/error status. Refresh restores the original deadline and persisted draft. At expiry, the worker freezes the last successfully saved draft even without a browser. Locking atomically saves the current editor contents. An early human lock does not shorten the opponent's deadline.

Twelve private security cases and eight functional cases each earn five points. **A win requires all 20 to pass.** If both qualify, draw; if neither qualifies, no winning patch. Time and changed lines are displayed separately. The rules explicitly allow human public-test iteration and one opponent generation attempt; this is a game, not an intelligence benchmark.

Practice results always say **Scripted opponent — no live model**. Login uses a correct fix; Files uses an incomplete prefix check; Notes denies all access. Their scores come from the real judge. The 0.8-second practice delay is a display delay, not inference.

![Active editor](docs/screenshots/active-1440.png)

History stores frozen sources, hashes, original results, explanations, and diffs in SQLite. It survives service restarts and is scoped to your local browser session cookie. Keep that cookie to reopen your history; clearing it starts a different local session. Replay creates a new round and never rewrites or automatically regrades an old result.

![Result comparison](docs/screenshots/results-1440.png)

## Optional live Ollama opponent

Run a local Ollama service with a model you have already installed. Patch Duel does not download one. Set these backend-only options in `.env`:

```dotenv
PATCH_DUEL_OLLAMA_URL=http://127.0.0.1:11434
PATCH_DUEL_MODEL=your-exact-installed-model-name
```

Use the exact name reported by `ollama list`. Cloud-backed models are rejected. The service address must be loopback HTTP and cannot be supplied by the browser. The native `/api/chat` request uses a JSON schema, `stream: false`, temperature zero, and no tools. The prompt includes only the frozen public challenge material. One generation attempt is allowed; invalid, failed, interrupted, or late responses make the duel unrated, with a valid human evaluation still available. Sources, not temperature zero, reproduce grades.

**Live generation has not been verified here because no Ollama model is configured.** Provider behavior and errors are tested with a deterministic provider substitute; grading always uses real Docker containers.

## Verify

```sh
make test        # Python tests, including real Docker grading and isolation
make test-unit   # runtime-independent tests only
make test-ui     # real Playwright UI + separate API/worker, ports 5175/8015
make check       # Ruff, TypeScript checks, production frontend build
```

Playwright uses `PATCH_DUEL_BROWSER` if set, otherwise `/usr/bin/chromium` when available, otherwise its managed Chromium. If needed, install Playwright's browser separately with `cd frontend && npx playwright install chromium`. No browser is downloaded by `make setup`. UI tests create disposable databases under `.data/e2e-*`, preserve the regular game database, and capture actual screenshots at 1440, 1024, and 390 px in `docs/screenshots/`.

See [verification evidence and tested versions](docs/VERIFICATION.md), [architecture](docs/ARCHITECTURE.md), [threat model](docs/THREAT_MODEL.md), and the [original build specification](docs/SPECIFICATION.md). Public contracts and readable fixtures live under `challenges/`; reference fixes and private cases are confined to `evaluator/` and never included in the browser bundle or opponent prompt.

## Troubleshooting

- **Python 3.12 not found:** run `uv python install 3.12`, then `make setup`. For an older checkout that asserts the default `python3` version, run `git pull --ff-only` first. Run `make doctor` and `make dev` only after setup succeeds; `.venv/bin/python` does not exist until the Python dependencies are installed.
- **Evaluator unavailable:** start Docker, check `docker info`, then rerun `make setup` and `make dev`. On macOS, install/open Docker Desktop and wait for its engine to start. Setup preserves your selected Docker context and client configuration, so the runner image is built using the same connection as grading. Check `make doctor` and worker logs. Practice still requires Docker.
- **Worker stale / interrupted job:** restart `make dev`. Leases recover interrupted grading with at most two dispatch attempts; interrupted live generation is marked unavailable and is never regenerated.
- **Live opponent unavailable:** select an exact installed local model, start Ollama, and restart the app. Practice has no model dependency.
- **Draft conflict:** reload the round before editing. Another tab may have saved a newer revision. Saving errors mean expiry will use the last successfully saved draft. You can correct an oversized draft or retry a failed save without ending the round.
- **Occupied ports:** stop your own existing launcher or choose different ports in `.env`. The launcher refuses to kill unrelated processes.
- **Docker permission denied:** repair your Docker installation outside this project. Do not remove container restrictions or run submitted code directly on the host.
- **Cleanup after a forced process kill:** job recovery removes the named container before retrying. `docker ps -a --filter name=patch-duel-job-` identifies only project candidate containers. Normal shutdown cancels active grading and removes them.

This is a local training app with synthetic data, not a public hostile-code service. There are no accounts, scanning targets, hosted integrations, or production security claims.
