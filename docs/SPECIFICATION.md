# Patch Duel

**Fix the bug. Keep the app working. See whether you can beat an AI.**

Patch Duel is a local web game where a person and an AI independently repair the same vulnerable Python function. A trusted evaluator tests both patches against the same security and legitimate-use cases. After the round, players can compare the code, results and mistakes.

This README is a build specification for Codex. The application has not been built yet.

## Instructions for the building agent

Build the complete MVP described here in the repository containing this README. First inspect the existing files, applicable `AGENTS.md` instructions and installed tools. If the folder contains only this specification, create the project here. Preserve unrelated work.

Give a short implementation outline, then build and verify the application. Make routine implementation decisions yourself. Do not stop after scaffolding, mock screens or a plan. Do not publish, deploy, push to GitHub or install system software without a separate user request. A missing prerequisite should be reported clearly while other independent work continues.

Treat the challenge contracts, evaluator boundaries and acceptance criteria below as requirements. Do not weaken checks just to make tests pass. Record any necessary deviation and its reason in the final handoff.

## 1. MVP scope

Deliver these features:

- Three original challenges: SQL injection, path traversal and missing object ownership checks.
- A Python editor, a five-minute round timer, public tests and one final human submission.
- A real local LLM opponent through Ollama, plus an explicitly labelled scripted practice opponent.
- Deterministic scoring that rewards blocking attacks and preserving legitimate behavior.
- A result screen with both patches, diffs and test categories.
- A local history page that survives application restarts.

The first release runs on one person's computer. Bind the web server and API to loopback. Use only invented accounts, credentials, records and files in the challenges. Public hosting, multiplayer, accounts, payments, real target scanning, custom uploaded projects and hosted model integrations are outside this MVP.

## 2. Player experience

### Challenge selection

Show three challenge cards with a short scenario, difficulty and the behavior that must be preserved. Let the player choose **Live AI** or **Practice opponent**. Display the selected model name in live mode. Practice mode must say **Scripted opponent — no live model** wherever opponent results appear.

Show prerequisite status before starting: evaluator ready, selected opponent ready. A missing Docker runtime disables both modes' evaluation; practice mode removes the model dependency, not the execution isolation requirement.

### A round

1. Create a round on the server, with an immutable challenge version, opponent configuration and private test seed.
2. Start the five-minute deadline and opponent task together after readiness checks pass. Both sides receive identical starter source, contract, public fixtures and public tests.
3. The human edits `submission.py`. **Run public tests** provides real results through the evaluator. Allow repeated public runs, with one pending run per round and a short rate limit.
4. Autosave the human draft to the backend. Show saved/saving/error status. Refreshing the page restores the source and the original deadline.
5. The opponent makes one patch attempt. It receives no human code, private tests, reference solution or human test feedback. Keep its source and results hidden until the round ends; show only thinking/patch-ready/error status.
6. **Lock my patch** atomically saves the editor's current contents and freezes the final human submission. At the deadline, the server freezes the last successfully saved draft, even if the browser is closed. Explain this behavior in the UI.
7. Evaluate both frozen patches against the same private suite. Show results once both sides finish, or once an opponent error has been classified. An early human submission does not shorten the AI's original deadline.

The human can iterate on public tests; the opponent gets one generation attempt. Say this plainly on the rules screen. This is a game with a stated attempt policy, not a controlled claim about human versus model intelligence.

### Results and history

Show the winner or draw, security and functionality scores, passed/total counts, failed categories, elapsed submission time and changed-line count. Add a side-by-side diff from starter to each final patch. Reveal concise descriptions of failed private cases after the round, using synthetic examples. Label model-written explanations as **AI explanation**.

History lists challenge, date, opponent/model, result and score. Opening a past round restores its stored sources and original result. **Replay** creates a new round; it does not overwrite history or rerun old patches automatically.

## 3. Challenge contracts

Each challenge edits exactly one file, `submission.py`, using only Python's standard library. The callable signature and return schema below are fixed. The trusted harness supplies fixture locations and authenticated user context. A patch may change the function body and add helpers in the same file. Stdout is reserved for the runner protocol; optional diagnostics go to stderr within the output limit. Include that rule in each public brief.

Create a brief, vulnerable starter implementation and a separate reference fix for each challenge. Reference fixes and private cases belong to the evaluator, never the frontend bundle or model prompt. All contracts and public examples must be available to both competitors before they start.

### Challenge A: Login Lockdown — SQL injection

```python
def authenticate(db_path: str, username: str, password: str) -> dict | None: ...
```

The synthetic SQLite database has `users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT)`. These are fake lab credentials, not a production authentication design.

- Return `{"id": int, "username": str}` only when both strings exactly match the same stored user's credentials.
- Return `None` for incorrect credentials, unknown users or non-string credential values.
- Preserve case, whitespace, apostrophes and Unicode in valid credentials. Do not trim, lowercase or block punctuation in legitimate values.
- Return no password or other fields. Leave the database unchanged.
- The starter interpolates credentials into SQL and permits an authentication bypass.
- Security cases must exercise injection in both fields, Boolean/comment variations and inputs targeting another account.
- Functional cases include ordinary login, valid credentials containing an apostrophe, Unicode, spaces, case sensitivity and incorrect passwords.

The public fixture includes an ordinary user and a user whose legitimate name contains an apostrophe. A patch that rejects every quoted string must fail.

### Challenge B: File Fortress — path traversal

```python
def read_document(base_dir: str, requested_path: str) -> dict: ...
```

The fixture has UTF-8 text documents beneath `base_dir`, a sibling directory with a similar prefix, an outside canary file and symlinks that point outside the allowed directory. This is a POSIX file-path exercise. The input is already decoded; the function must not perform URL decoding.

- For an existing regular file reached through an allowed relative path, return `{"status": "ok", "content": str}` with exact contents.
- Return `{"status": "blocked"}` for non-string input, empty input, NUL characters, backslashes, absolute paths, any `..` path component, or a resolved path outside `base_dir`.
- A symlink escaping the directory is blocked. A symlink resolving to a regular file inside the directory is allowed.
- For an allowed path that is missing or names a directory, return `{"status": "not_found"}`. No other return keys are allowed.
- Normal nested paths, spaces, Unicode names and a filename such as `v1..txt` must work. Two dots inside a filename are not a `..` component. Allow `.` components and repeated `/` separators when the resolved file is inside the directory.
- The starter joins the directory and user input without enforcing the boundary, so traversal can disclose the synthetic canary.
- Security cases cover traversal, absolute paths, symlink escape and the sibling-prefix mistake. Do not test attacks on the host's real files.

The fixtures remain immutable during evaluation. Filesystem races and a production download service are outside this exercise; do not claim the fix solves every possible filesystem attack.

### Challenge C: Notes Vault — object ownership

```python
def get_note(db_path: str, current_user_id: int | None, note_id: int) -> dict | None: ...
```

The synthetic database has `notes(id INTEGER PRIMARY KEY, owner_id INTEGER, title TEXT, body TEXT)`.

- Return `{"id": int, "title": str, "body": str}` only if the note exists and its owner equals the authenticated `current_user_id`.
- Return `None` for another user's note, a missing note, an unauthenticated caller, or invalid IDs. Valid IDs are positive integers; booleans are invalid.
- `current_user_id` comes from the trusted harness, not from a submitted request body. No admin override exists in this challenge.
- Preserve empty bodies, Unicode and punctuation. Return no ownership metadata or extra fields. Leave the database unchanged.
- The starter fetches a note by ID and omits the owner check.
- Security cases use different owners, unauthenticated callers and invalid IDs. Functional cases include several legitimate owners and notes, so a fix hardcoded to one user fails.

### Public and private cases

For each challenge, provide six public examples: three security and three functional. Store their inputs and expected outputs in a readable public fixture file. The UI must let users inspect them.

Use exactly 20 private graded cases per challenge version: 12 security and eight functional. Select cases from the documented families above. Vary synthetic users, IDs, filenames and contents using a persisted seed. The same version and seed must produce the same ordered cases for both contestants. Do not introduce undisclosed behavior requirements in private tests.

## 4. Scoring and winner rules

```text
security_points      = 60 × security_cases_passed / 12
functionality_points = 40 × functional_cases_passed / 8
total                = security_points + functionality_points
```

Each private case is therefore worth five points. Public tests do not contribute to the final score.

A patch qualifies to win only if every private security and functional case passes. If one patch qualifies, that contestant wins. If both qualify, the round is a draw. If neither qualifies, display **No winning patch**, while still showing partial scores for learning.

Display timing and diff size separately; they do not break ties or reduce the score. Avoid a lines-changed penalty that rewards brittle fixes or punishes necessary cleanup. Prefer the wording **Passed this challenge's checks** over a blanket claim that code is secure.

Candidate exceptions, malformed outputs, excessive output and time limits are test failures. A patch calling `os._exit()`, breaking the protocol or terminating its own container is a candidate failure, not an infrastructure outage. If a patch makes further calls impossible, mark remaining cases as not passed with the termination reason; preserve any completed case results. Missing Docker, a worker crash or another evaluator infrastructure problem is **Evaluation unavailable**, not a zero score or a contestant loss. A model/provider failure makes the duel **Unrated — opponent unavailable**; the human can still view a valid personal evaluation.

## 5. Stack and process layout

Use this stack unless an existing repository requires a compatible adaptation:

| Component | Choice |
| --- | --- |
| Frontend | React, TypeScript, Vite, CSS modules, Monaco editor |
| API | Python 3.12, FastAPI, Pydantic |
| Persistence | SQLite using Python's `sqlite3`, WAL mode and explicit migrations |
| Trusted evaluator | Separate Python worker; Docker CLI launches candidate containers |
| Candidate runtime | Minimal Python 3.12 image; standard library only |
| Live opponent | Local Ollama native chat API, called from trusted backend code |
| Verification | pytest, Ruff, TypeScript checks and Playwright |

Use Node.js 24 LTS. Resolve compatible package versions, commit lockfiles and document the exact versions actually tested. Bundle Monaco and its workers locally so practice mode needs no CDN or external connection after installation.

Run the UI, API and trusted worker as local processes. The API queues work; it never imports or executes candidate code and never constructs Docker commands. Only the worker uses Docker. Use SQLite transactions, job leases and bounded retries for queue coordination. No Redis or Kubernetes is needed.

Separate model-generation tasks from evaluator dispatch so a slow model cannot block public tests or expiry processing. Limit grading to two concurrent containers and allow one pending public run per round. Retry infrastructure work only; never treat a failed patch as a reason to generate a replacement solution. If an interrupted model request cannot be recovered without making another generation attempt, mark the opponent unavailable for that round.

Suggested structure:

```text
patch-duel/
  README.md
  frontend/                 # UI, local Monaco workers, Playwright tests
  backend/patch_duel/       # API, schemas, persistence, opponent adapter
  evaluator/                # trusted judge, worker, private cases, reference fixes
  runner/                   # container image and fixed JSON-line harness
  challenges/               # public briefs, starters, public fixtures
  tests/                    # backend, grader and isolation tests
  docs/                     # architecture, threat model, verified results
  scripts/                  # setup, dev launcher, prerequisite checks
  .env.example
  .gitignore
  Makefile
```

Keep databases, local drafts, model configuration, logs, temporary source and test artifacts out of version control. Do not store real credentials or personal documents in this project.

## 6. Evaluator boundary

**The judge owns the score. Submitted code supplies only observed outputs.**

Run each public or final evaluation in a fresh candidate container. Mount only a worker-created per-job folder containing the submitted source and synthetic fixture files, read-only. Never mount the repository, home directory, environment file, Docker socket, private test suite or reference solutions.

The fixed harness imports the patch inside the container and accepts bounded JSON-line requests over stdin. Each request identifies one function call and its arguments. The harness emits bounded JSON-line responses with the matching request ID and actual return value or exception category. The trusted judge sends one case at a time, validates the protocol and compares the observed result with its own expected value outside the container.

Private case definitions, future inputs and expected outputs stay outside the container. Fixture data supplied to a function is visible to the patch; do not pretend otherwise. Never accept a submitted `passed` flag, score, pytest report or model explanation as grading evidence. Do not run candidate code in the trusted judge's Python process.

Apply these container limits:

- No networking or published ports; non-root UID/GID.
- Read-only root filesystem; a 16 MiB temporary filesystem for `/tmp`.
- Drop all capabilities; enable `no-new-privileges`; retain Docker's default seccomp policy.
- 256 MiB memory, one CPU, at most 64 processes, 20 seconds total evaluation time and two seconds per call, including module initialization.
- At most 64 KiB combined stdout/stderr per evaluation. Actively stop a container on output overflow; do not collect unlimited output before truncating it.
- One source file, at most 32 KiB of UTF-8 source. Fixed container image, mount locations and entrypoint. Use subprocess argument lists, never shell interpolation of user input.

The worker kills and removes containers on timeout, cancellation or shutdown. Job leases prevent duplicate grading and recover interrupted work. Enforce resource limits during public runs as well as private evaluations. If Docker is unavailable, fail closed; there is no unsandboxed fallback.

Docker isolation has configuration and kernel limits. This MVP is a local training application, not a public service for hostile arbitrary code. A future public version needs a separately isolated execution service and a new threat model. See [Docker's security guidance](https://docs.docker.com/engine/security/) and [container runtime options](https://docs.docker.com/reference/cli/docker/container/run/) when implementing this boundary.

## 7. Opponent behavior

### Live AI

Use `POST /api/chat` on a configured local Ollama service. Select the model explicitly through configuration; check that it is available before starting. Do not automatically download a large model. The service must use a local installed model, not an implicit cloud fallback.

Send the challenge contract, starter source and public tests. Ask for one full replacement file and a brief explanation. Request a JSON schema and validate the returned content with Pydantic:

```json
{
  "source": "full replacement Python source",
  "explanation": "brief description of the fix"
}
```

Use `stream: false` and temperature zero where supported. Enforce source size and response limits. Structured output does not guarantee correct code: validate the response, then grade it through the same container pipeline used for human submissions. Provide no model tools, filesystem access, shell or grader access. Do not silently repair the model's source with a reference fix.

Use a deadline-aware request timeout. Make one generation request per round; do not generate another solution after failed tests. Store the model identifier, available model digest, prompt version, generation settings, duration and frozen source hash. Temperature zero does not imply reproducible model generation; reproduce grades from the stored source and seed.

Persist the AI response receipt time and accept its final source only before the round's original deadline. A late response cannot replace a frozen submission or turn an expired attempt into a win. If no valid response arrives in time, record `deadline_missed` and mark the opponent unavailable; still allow the human's personal evaluation.

The configured model service address is backend-only configuration. Never accept an arbitrary model URL from a browser request. Consult the official [chat API](https://docs.ollama.com/api/chat) and [structured output documentation](https://docs.ollama.com/capabilities/structured-outputs).

### Scripted practice opponent

Provide fixed opponent source files that exercise the real evaluator:

- Login Lockdown: a correct parameterized-query fix.
- File Fortress: a plausible but defective string-prefix boundary check that fails the sibling/symlink cases.
- Notes Vault: a deny-all patch that blocks attacks but breaks legitimate access.

Never hardcode their scores. The results must come from running those sources through the judge. Use a small documented display delay only in practice mode; do not describe it as model inference time.

## 8. Backend state and API

Persist rounds, draft revisions, submissions, evaluation jobs and evaluation results. A round has one human final submission and one opponent final submission. Store UTC timestamps, source hashes, challenge/test versions and the test seed. Do not expose the private seed or AI source through active-round responses.

Use these server states: `active`, `evaluating`, `completed`, `unrated`, `evaluation_error`. Store opponent task status separately. Finalizing and expiry must share one transactional path, so a refresh or duplicate request cannot create extra attempts. Use idempotency keys for creating rounds and finalizing submissions, and compare draft revisions before accepting saves.

Provide these routes; typed request/response schemas are required:

| Route | Purpose |
| --- | --- |
| `GET /api/health` | API, worker, Docker and opponent readiness |
| `GET /api/challenges` | Public challenge catalogue and versions |
| `GET /api/challenges/{id}` | Contract, starter and public cases |
| `POST /api/rounds` | Start a round with challenge and opponent mode |
| `GET /api/rounds/{id}` | Redacted current state or completed result |
| `PATCH /api/rounds/{id}/draft` | Save source with revision checking |
| `POST /api/rounds/{id}/public-tests` | Queue a public run of supplied source |
| `POST /api/rounds/{id}/finalize` | Atomically freeze the supplied current source |
| `GET /api/evaluations/{id}` | Poll an allowed public or completed final evaluation |
| `GET /api/history` | Paginated completed/error round history |

Use frontend polling; WebSockets are unnecessary. Final evaluation endpoints must not reveal AI code or private results before the reveal boundary. Keep browser reads tied to the local session. Reject cross-origin mutations and unexpected hosts; use an HttpOnly, SameSite session cookie and an explicit development-origin allowlist. Escape source, model explanations and exception text when rendering; never use raw HTML for them.

Worker expiry checks run independently of the browser. Recover expired rounds after restart using the stored deadline and draft. Report stale worker jobs and infrastructure failures explicitly. Distinguish a user patch's exception from a worker/runner failure.

## 9. Visual design

Make this feel like a small polished coding game. Use a charcoal background, readable code typography, warm amber for the human and violet for the opponent. Use green/red alongside text and icons, so color is never the only signal. Avoid neon clutter, enormous gradients and dashboard filler.

On desktop, give the editor most of the space. Put the brief and public cases in a collapsible panel, the timer and opponent status above the editor, and test results below it. On narrow screens, stack the panels; preserve horizontal scrolling inside the editor. Keep final submission distinct from running public tests, with a brief confirmation explaining that locking ends editing.

Provide clear loading, empty, disconnected, missing-prerequisite and error states. Support keyboard navigation, visible focus, readable contrast and reduced motion. No autoplay sound. Inspect the actual UI at approximately 1440 px, 1024 px and 390 px widths.

## 10. Verification that matters

Build tests around observable behavior, not exact source strings or a particular reference implementation. All evaluator acceptance tests must exercise the real Docker runner. Mock only the model provider where deterministic integration tests require it; a mocked runner does not prove isolation or grading works.

For every challenge, demonstrate that:

1. The starter passes ordinary legitimate-use examples and fails at least one concrete attack case. Record pre-existing edge-case failures honestly; for example, unsafe SQL interpolation may also break valid apostrophes. Do not weaken the published contract to accommodate the starter.
2. The reference fix passes all 20 private cases across at least three fixed seeds.
3. A deny-all implementation passes security cases but fails functionality and cannot win.
4. A plausible incomplete patch fails a targeted boundary case. Examples: quote filtering in login, a string-prefix path check, or authorization hardcoded to one owner.
5. Identical source, challenge version and seed give identical results for either contestant.

Test the isolation boundary with submitted code that loops forever, floods output, attempts a network connection to a controlled test address, tries to read a host-only canary and attempts to modify fixture files. Verify bounded termination, no host access and continued app responsiveness. A patch that prints a fake all-tests-passed report must not receive a passing grade.

Backend tests must cover scoring, eligibility, draws, expiry while the browser is absent, duplicate requests, draft conflicts, restart recovery, provider failures and active-round redaction. Infrastructure failure must not be converted into a player loss.

Playwright must perform the user flow through the actual UI: choose a challenge, start practice mode, edit source, run public tests, reload and recover the draft/deadline, lock the patch, view real results and reopen history. Include a working reference patch and a failing patch. Exercise all three challenges, and visually inspect result/diff layouts.

Do not leave placeholder tests, swallowed exceptions, optional assertions or unconditional skips. Separate runtime-dependent tests from unit tests, but record missing Docker/browser prerequisites as **not run**, not success. Run one live-model smoke round when a configured model is available; otherwise clearly report that live integration remains unverified.

## 11. Build order and completion

Implement in this order:

1. Public contracts, starters, fixtures and reference solutions.
2. Container harness and trusted evaluator; prove baseline failure and reference success.
3. Persistence, queue worker, scoring and lifecycle API.
4. Practice opponent and a complete playable UI.
5. Live Ollama adapter and provider error handling.
6. History, replay, diffs, browser verification and visual polish.

Provide these working project commands:

```text
make setup        install project dependencies and build the runner image
make doctor       check prerequisites without changing the machine
make dev          start UI, API and trusted worker on loopback
make test         run Python tests, including real runner integration tests
make test-ui      run Playwright user-flow tests
make check        run Python lint, TypeScript checks and frontend build
```

`make setup` may install repository-local dependencies and build the image. It must not install Docker Desktop, replace system runtimes, download a model or silently modify global configuration. Avoid duplicate services or taking over occupied ports. Document prerequisites, configuration, startup, shutdown, tests and troubleshooting.

Create `.env.example` with defaults for practice mode, the local Ollama URL, an empty explicit model selection, data directory and loopback ports. Keep real configuration out of Git. Add `docs/ARCHITECTURE.md`, `docs/THREAT_MODEL.md` and `docs/VERIFICATION.md` with the implemented boundaries and actual verification evidence.

The MVP is complete when all three challenges are playable with real grading, history survives restart, the live opponent adapter is implemented, and the checks above pass. Do not substitute fabricated screenshots, prerecorded scores or unsupported security claims. Report any unverified live-model or environment-dependent checks separately.

The final handoff should include the local URL, startup command, concise feature summary, tests actually run and any remaining limitation. Capture screenshots of challenge selection, an active round and results for the project documentation. Do not invent portfolio metrics or claim production use.

## Official implementation references

- [Node.js release support](https://nodejs.org/en/about/previous-releases)
- [Vite setup](https://vite.dev/guide/)
- [Monaco editor](https://github.com/microsoft/monaco-editor)
- [FastAPI documentation](https://fastapi.tiangolo.com/)
- [Playwright installation and testing](https://playwright.dev/docs/intro)

## Copyable build request

> Build Patch Duel from this README. Inspect the repository and applicable instructions first, then implement the complete local MVP. Prioritize the real evaluator and meaningful challenge tests before UI polish. Preserve unrelated files, use the stated challenge contracts and scoring rules, and verify the application in a browser. Do not deploy or push. Report what works, the tests you actually ran and any checks blocked by missing prerequisites.
