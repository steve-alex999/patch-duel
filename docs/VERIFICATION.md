# Verification evidence

Verified in the development workspace on **2026-10-07**. This document reports real commands and results, not a production deployment or a restored cloud-task validation. The original checkout was empty; the implementation is new. Verification did not deploy or publish the app, install system runtimes, or download a model.

## Toolchain actually used

| Component | Tested version |
| --- | --- |
| Host Python | 3.12.14 |
| Candidate Python | 3.12.15 |
| Node / npm | 24.19.0 / 11.9.0 |
| FastAPI / Pydantic | 0.142.3 / 2.13.5 |
| Uvicorn / HTTPX | 0.54.0 / 0.28.1 |
| pytest / Ruff | 8.4.2 / 0.16.10 |
| React / Vite / TypeScript | 19.3.0 / 6.4.4 / 5.9.3 |
| Monaco | 0.55.1 |
| Playwright / Chromium | 1.63.0 / 151.0.7922.173 |
| Docker daemon | 28.4.0 |

Python dependencies are frozen in `uv.lock`; Node dependencies in `frontend/package-lock.json`. The runner base is `python:3.12-slim@sha256:05cda9777409a9c3ffddd94a4c476b79f0769a0b4857f0c7ed9226b6800b0d6f`. The final built image was `sha256:b1d93d6809288d1e7e56f916efbbc5b5bde4c2a418538788ca6fbb72f2e6217d`.

## Commands and outcomes

- `make setup`: passed with frozen dependency installs and a real Docker image build. Repeated after the initial installation; local Docker build configuration is used when the platform home is read-only. No tracked configuration/lockfiles are changed by setup.
- `make doctor`: passed required prerequisites. Live mode is reported optional/unavailable because no model is selected.
- `make test`: **69 passed, zero skipped**, comprising 25 runtime-independent tests and 44 Docker-dependent tests. Candidate grading was never mocked or run inside the trusted process.
- Browser checks: **eight duel/responsive flows passed** in the full Playwright run. The added autosave size-limit/recovery check passed separately with `cd frontend && npm test -- --grep 'oversized autosave'` after correcting its wait for Monaco's hidden native input. **Nine browser checks passed across these runs**; the previous combined run recorded eight passes and that test-selector failure, not an application failure.
- `make check`: Ruff passed; TypeScript passed; production Vite build passed. Monaco is loaded as a separate local chunk (about 3.7 MB uncompressed); Vite reports its standard large-chunk warning. This is a size warning, not a failed build or CDN dependency.

The pytest run emits one upstream Starlette deprecation warning recommending HTTPX2 for its future test-client implementation. The installed HTTPX client and all current tests work; the warning was not suppressed.

## Challenge evidence

All three reference fixes passed every private case at seeds **17, 42, and 2026** (20/20 per challenge/seed), and all six public cases. Repeated grading of identical source, version and seed produced identical ordered outcomes and scores for either contestant.

Each vulnerable starter passed an ordinary legitimate case and returned an incorrect result for a concrete attack. Login interpolation also fails valid apostrophes with a SQLite exception; that pre-existing starter failure is explicitly asserted rather than weakening the public contract. File traversal exposes the synthetic outside canary; missing ownership permits another owner's note. No real target data was used.

Deny-all patches passed all 12 security cases but failed legitimate functionality and did not qualify. Negative functional cases still earn points when the correct return is denial: the login deny-all earns 80, notes earns 70, and files earns 60. These partial scores never declare a win. Tests of plausible incomplete fixes detect quoted-credential rejection, sibling-prefix traversal, and authorization hardcoded to one owner. Practice opponent grades were produced by the same runner: login qualifies, files fails six security checks, and notes denies legitimate owners. No UI scores are hardcoded.

Seeded fixtures vary synthetic users, IDs, filenames and contents. Public cases remain readable JSON. The suite has exactly 12 security and eight functional private cases with no undisclosed requirements. Input and expected/observed output details become visible after reveal for learning.

## Isolation and lifecycle evidence

Real submitted patches exercised import-time and call-time infinite loops, stdout/stderr floods, self-termination, a forged passed/score report, host-only canary reads, fixture writes, and a connection to a controlled host loopback listener. Tests verified bounded failure, no fixture/host-canary access, no listener connection, preservation of completed results after termination, clean cancellation/removal, and a healthy subsequent dispatch. Docker's actual limits and default seccomp remain enabled; there is no unsafe fallback.

Backend tests verified exact schema comparisons, scoring, eligibility, all winner/draw/no-winner outcomes, source-size rejection, cookie/session/origin/Host restrictions, create/finalize duplicates, revision conflicts, one pending public job and rate limit, independent expiry without a browser, restart recovery, frozen public material, active-round redaction, private-result access control, deadline preservation, late opponent rejection, provider failure as unrated, infrastructure error without a fabricated score, global grading-slot limits, and interrupted-generation classification without a second generation attempt. A deliberately stalled model task did not block real public grading or expiry.

History survived rebuilding the API/Store against the same database and session, preserving both sources and evaluation results without regrading. Browser reloads preserved drafts and the original deadline.

## Browser evidence

The Playwright suite drives Chromium through the real UI, API, worker and Docker runner. It covers each challenge with a working reference patch and a failing deny-all patch: select practice, paste into Monaco through the clipboard, autosave, run public checks, reload, verify source/deadline recovery, confirm final lock, view stored scores/diffs, and reopen history. Responsive checks exercise 1024 and 390 px in addition to the default 1440 px. Actual screenshots capture selection, the editor, and real graded results at all three widths; no page-level horizontal overflow was found. Keyboard editing and native confirmation dialogs are exercised. The additional recovery check posts an oversized draft to the real API, verifies rejection leaves revision 0 and the original draft intact, then corrects the editor contents, saves successfully and passes all six public checks through Docker. Saving errors leave editing available; revision conflicts require reload.

Screenshots under `docs/screenshots/` were visually inspected. Monaco and diff panels preserve horizontal scrolling internally; mobile pages stack panels. A full successful human patch scored 100/100; the displayed scripted File Fortress patch scored 70/100 and failed the expected sibling/boundary checks.

## Remaining limits

- **Live Ollama smoke round: not run.** Neither an installed Ollama executable nor an explicit model is available here. The adapter, schema, bounded responses, prompt isolation, settings, provider errors, and deadline rules are tested with a substituted provider; actual model inference remains unverified. Configure an installed local model in `.env` and run a live round to verify it. No credentials are required for practice.
- Fresh cloud-task restoration and environment publication have not been performed. `install_script` and `start_skill` were saved in the cloud configuration draft for review; no secrets, runtime variables or network policy changes were needed. Review/save the draft in environment settings, then publish the environment for cloud reuse. These draft writes did not execute commands, publish a snapshot or deploy the app.
- Docker is a local training boundary with kernel/runtime limits, not a public hostile-code service. Filesystem races are outside the file challenge. See `THREAT_MODEL.md`.
