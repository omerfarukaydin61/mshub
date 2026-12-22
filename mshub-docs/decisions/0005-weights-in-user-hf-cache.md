# 0005 — The user downloads weights into the HF cache; entries mount it read-only and offline

Date: 2026-12-21 · Status: accepted

## Context

SAM 3 and Hunyuan3D-2 are not on the machine yet. Entries could download them on first use, but
that would bring three problems:
- an HF token would be needed inside the containers (SAM 3 is a gated repo);
- the duration of the first run would be unpredictable;
- a container would be able to write to a shared cache.

The user chose to download the weights themselves.

## Decision

- The user runs `hf download <repo>` on the host; the weights go into the default HF hub
  cache (`MSHUB_MOUNT_HF_CACHE`).
- Every manifest lists its weights by HF repo ID. The hub:
  - checks their presence (a non-empty snapshot) for `mshub ls` / `mshub info`;
  - refuses to start an entry with missing weights and returns the exact `hf download`
    command(s) as the answer.
- Entries mount only the `hub/` cache folder, read-only, and run with `HF_HUB_OFFLINE=1`.
  The token file is never mounted.

## Consequences

- No secrets in containers; runs are predictable; mshub never modifies the cache.
- Weights that are not on Hugging Face will need another mechanism later (new decision).
- `mshub pull` is absent on purpose.
