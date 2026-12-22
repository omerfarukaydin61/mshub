# 0002 — An always-on hub manages Docker; the `mshub` CLI is a thin HTTP client

Date: 2026-12-21 · Status: accepted

## Context

Models must start when a request arrives, stay warm for a while and stop when idle. They all
share a single 16 GB GPU. There were two options:

| Option | Cost |
|---|---|
| A. A hub service in Docker (with the Docker socket) + a thin CLI | an always-on container; socket access is equivalent to root |
| B. CLI only; containers stop themselves when idle | GPU accounting, queueing and state logic in every CLI call; a race when two terminals start the same model; no central place for help and status |

## Decision

Option A (the user's choice). `mshub-hub` is a small FastAPI service:
- always on (`restart: unless-stopped`), without a GPU;
- bound to `127.0.0.1`, with `/var/run/docker.sock` mounted;
- it owns the catalog, builds, lifecycle, GPU arbitration, job queues and idle
  reaping.

`mshub-cli` is installed on the host and talks only to the hub's HTTP API.

## Consequences

- The single truth about what is running and what is free is kept in one place; concurrent CLI
  calls are safe.
- The hub is a single point of failure. It keeps no database; after a restart it adopts running
  containers from their labels.
- Because of its Docker socket access, the hub must never listen on anything but `127.0.0.1`.
