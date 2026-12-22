# 0006 — One GPU is shared through a VRAM budget; idle models are evicted LRU, apps only on request

Date: 2026-12-21 · Status: accepted

## Context

There are 16 GB of VRAM. SAM 3, Hunyuan3D-2 (with texture) and ComfyUI can each take most of it.
Two of them together can exhaust the memory and crash in the middle of a job. Under Docker
Desktop/WSL2, measuring real VRAM per container is not reliable (?). The hub therefore needs a
simple and predictable rule.

## Decision

- Every GPU entry declares `vram_gb` (measured once, when the entry is implemented).
- The hub keeps a ledger of running entries. It never starts a new entry if the ledger would
  exceed `MSHUB_VRAM_BUDGET_GB`.
- If a new entry does not fit, the hub stops `ready` (idle) **models**, least recently used
  first, until it fits.
- `busy` entries are never evicted. Apps are evicted only if the call passes
  `--evict`.
- If it still does not fit: a `vram_busy` error listing the holders. With `--wait` the job waits
  in the queue until there is enough room.

## Consequences

- Predictable. As long as the estimates are honest, loading two models at once does not cause an
  OOM.
- Estimates can be wrong; a measurement-based approach is in the backlog (04).
- Processes that use the GPU outside mshub (games, Windows ComfyUI) are not visible; the budget
  leaves a margin for the desktop.
