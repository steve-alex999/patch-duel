# Architecture

Three loopback processes run under `make dev`: Vite/React at 5173, FastAPI at 8000, and a trusted Python worker. The API never imports candidate source or constructs Docker commands. The worker owns container dispatch; model generation has a separate executor.

```mermaid
flowchart LR
  UI[React + local Monaco] --> API[FastAPI / local session]
  API --> DB[(SQLite WAL)]
  DB --> W[Trusted worker / leased jobs]
  W --> G[Trusted judge / expected values]
  G --> C[Fresh restricted Docker container]
  W --> O[Loopback Ollama / public prompt only]
  C -->|Observed values only| G
  G --> DB
```

## Persistence and lifecycle

`Store` applies explicit migrations in an immediate transaction (schema version 2). SQLite WAL and busy timeouts coordinate API and worker processes. Tables store rounds, every saved draft revision, unique human/opponent submissions, jobs, immutable evaluation results, and readiness heartbeats.

Round creation freezes the challenge version and complete public snapshot, private seed, mode, model identifier/digest, and original 300-second deadline. Public snapshots, not current editable files, are returned in round responses and used in model prompts, public runs, and result diffs. The private evaluator in this release implements challenge version 1; changing its semantics requires a new version and retaining the old implementation for pending rounds.

States: `active` → `evaluating` → `completed`, `unrated`, or `evaluation_error`. Opponent thinking/patch-ready/error is separate. Finalize and expiry share one transactional freeze function; one submission per side is enforced by a primary key. Creation and manual finalization use idempotency keys; draft saves use revision comparisons. Expiry freezes the persisted draft, not late browser contents.

The worker checks expiry independently every 250 ms, including restart recovery. Queue dispatch uses a 45-second lease refreshed by the main loop. A maximum of two grading jobs and one generation job may be running across workers sharing this database. Container evaluation retries infrastructure failures at most once. Candidate failures are completed results and are never retried as infrastructure. Interrupted model jobs become unavailable without another generation attempt. A returned model patch must have an accepted receipt before the immutable deadline and cannot replace an already classified opponent error or terminal result.

Result rows preserve observed case outcomes and source hashes. Early human submission leaves the original opponent deadline intact. AI source and private results remain redacted until a terminal round state. Private evaluation endpoints also enforce the reveal boundary and local session. History reads persisted results without regrading; replay creates a new record.

## Grading

Each version has six readable public examples (3 security / 3 functional) and exactly 20 private cases (12 / 8). A seeded PRNG varies synthetic records, identifiers, document contents, and canaries. Both sides receive the same ordered private suite. Fixtures disclose data necessary for the callable but not private test definitions, future requests, expected answers, or reference fixes.

Only a per-job read-only folder containing source and synthetic fixtures is mounted. The fixed image contains a fixed JSON-line harness. Its trusted readiness handshake happens before candidate import, so Docker startup is infrastructure time. Import and each call have two seconds; candidate execution has 20 seconds total. Docker dispatch has a separate 15-second bound. The judge sends one call at a time, checks the matching ID and exact response schema, and compares values recursively with strict JSON types. Output is actively read through selectors, bounded to 64 KiB combined stdout/stderr, and the container is removed on failure or completion. No user-provided score, passed flag, or report is trusted.

All private cases are worth 5 points. Eligibility requires security 12/12 and functionality 8/8. Both eligible: draw; neither eligible: no winning patch. Model failures produce `unrated`, not a loss. Missing Docker, startup failures, worker exceptions, and exhausted infrastructure retries produce unavailable evaluations without a fabricated zero score. Candidate exceptions, protocol corruption, timeouts, output overflow, and self-termination produce failed cases while retaining completed observations.

## Opponent and browser

Ollama uses backend-only loopback configuration, checks installed model metadata, rejects cloud models, and performs one schema-constrained native chat request with temperature 0. Bounds: source 32 KiB UTF-8, response 128 KiB, explanation 4,000 characters, and deadline-aware network timeout. Settings, prompt version, model digest, duration, receipt and frozen source/hash are persisted. No credentials, model tools, evaluator material, human code, or human feedback are supplied.

React polls round state and evaluations. Monaco and the worker bundle are local. Autosave is debounced and serialized; current editor contents are sent atomically on lock. Immutable deadline plus server time determines the timer. Native dialogs provide keyboard focus handling. Source, diffs, examples and explanations render as text. CSS modules implement desktop, tablet, stacked mobile layouts, visible focus, text/icon status and reduced motion.
