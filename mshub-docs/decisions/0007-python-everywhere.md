# 0007 — Hub, CLI and workers are Python; no shared worker library; the CLI is a host tool

Date: 2026-12-21 · Status: accepted

## Context

All the models are Python/PyTorch. The hub needs a Docker SDK and an HTTP server. The CLI must
work from any folder on Windows. A shared "worker SDK" package would remove a few dozen repeated
lines per worker, but it would tie every worker image to a single version of it.

## Decision

- Python everywhere; `uv` for projects and lock files.
  - hub: Python 3.12, FastAPI, docker SDK (the `docker` package), pydantic.
  - CLI: Python ≥ 3.12, `httpx2`, `rich`. Installed with `uv tool install --editable ./mshub-cli`,
    so it runs on the host's Python and is on `PATH` as `mshub`.
  - workers: Python on the pinned CUDA 12.8+ PyTorch base image + the model's own stack;
    FastAPI for the two contract endpoints.
- No shared worker library. Each worker implements the contract itself; `services/echo`
  is the reference implementation to copy.
- `mshub-cli` is a host tool, not a container: it has no Dockerfile and no compose service.
  It is still a component with its own directory, tests and version.

## Consequences

- One language and one toolchain across the repo.
- Contract changes are applied to each worker by hand (there are few workers; same commit).
- `check_component` will warn that `mshub-cli` has no Dockerfile; this decision is the answer to it.
