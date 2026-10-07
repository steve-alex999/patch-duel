# Threat model

This MVP runs on one person's computer, with invented lab accounts, passwords, records, notes and files. It is not a public hostile-code execution service, authentication product, filesystem download service, or scanner. A public version requires a separately isolated execution service and a new threat model.

## Candidate boundary

Submitted Python is untrusted. The API never executes it. The judge never imports it. Each evaluation runs in a fresh fixed Python 3.12 Docker image, with only worker-created source and synthetic fixtures mounted at `/job`, read-only. Private cases, expected values, future requests, reference fixes, the checkout, home directory, `.env`, Docker socket and host canaries are not mounted. Candidate code necessarily sees its fixture data, current input, and the fixed harness.

Container settings: `--network none`, non-root UID/GID 65534, no ports, read-only root, 16 MiB `/tmp` tmpfs with `noexec,nosuid`, all capabilities dropped, `no-new-privileges`, default Docker seccomp retained, 256 MiB memory/no extra swap, 1 CPU, and 64 processes. Two grading slots are coordinated transactionally. One-call-at-a-time protocol, two-second import/call limit, 20-second candidate execution budget, 32 KiB source, and 64 KiB combined stdout/stderr prevent unlimited execution or buffering. The worker removes containers on termination, cancellation, shutdown and successful completion; leased job names allow recovery after a forced crash.

The trusted judge alone computes the score. JSON response IDs, schemas and values are validated; Python booleans cannot masquerade as integer IDs. Fake passed flags or test reports do not count. A malformed response or candidate death fails the remaining cases, preserving prior observations. Infrastructure problems are separate and cannot declare a contestant loser. Image bases are digest-pinned; normal TLS and Docker artifact verification remain enabled.

Docker shares the host kernel and relies on correct daemon/runtime configuration. It is a substantial local boundary, not a guarantee against kernel exploits. Docker permission belongs only to the trusted worker. Do not expose the API, Vite server or Docker socket publicly. On abrupt OS/process death, a daemon outage may prevent immediate removal; restart recovery retries named-job cleanup. Operators must investigate persistent daemon failure.

## Local web surface

The launcher and API bind to loopback. Host headers are restricted to configured localhost/127.0.0.1 ports. Explicit development origins are allowed; unexpected origins and cross-site fetches are rejected for reads and mutations. An HttpOnly, SameSite=Strict cookie scopes local round reads and history. Random round IDs and session tokens are not accounts or a multiuser authentication system. Other programs already running as the local user remain trusted/outside this browser boundary.

API request schemas enforce source size, valid challenge/mode values, revision checks and idempotency. Model URLs are never accepted from the browser. React renders source, exception categories and explanations as escaped text without raw HTML. No CDN, analytics, telemetry, real credentials, or external model integration is required in practice mode. Databases, local drafts, temporary sources, model settings and logs are ignored by Git.

## Model boundary

A configured loopback Ollama service with an explicitly installed fully local model receives only the frozen public contract, starter and examples. It has no tools, shell, grader access, private cases, reference solution or human feedback. Structured JSON output is validated but does not establish correct code; the resulting source is graded with exactly the human pipeline. No automatic model download, silent reference substitution or regeneration occurs. Cloud-backed model metadata is rejected. The local Ollama service is a trusted configuration prerequisite; a hostile replacement service cannot award itself a score.

## Challenge limits

SQL credentials are deliberately fake/plaintext lab data. Exact matching and preservation, not production password storage, are the exercise. File Fortress is POSIX, already-decoded input with immutable fixtures; no filesystem-race or production-download claim is made. Notes Vault's current-user ID is harness-authenticated context, with no admin override. Private cases use only the published contract families.

See Docker's [security guidance](https://docs.docker.com/engine/security/) and [runtime options](https://docs.docker.com/reference/cli/docker/container/run/).
