# 0011 — The hub computes whether an entry can run right now; the CLI shows it in color

Date: 2026-12-22 · Status: accepted

## Context

The user wanted to see the status of every model in color when typing `mshub`: green if it is
ready on the GPU, orange if it can be loaded onto the GPU, red if it cannot (e.g. the weights
have not been downloaded).

The catalog response has `state`, `weights` and `vram_gb`; `ps` gives the VRAM ledger. But the
answer to "can it be loaded" depends on the arbiter's eviction rule (0006): idle models are
evicted automatically, idle apps only with `--evict`, `busy` entries never.
If the CLI computed this itself, the rule would live in two places.

## Decision

Requested and approved by the user (2026-12-22).

- The hub adds `availability: {status, reason}` for every entry to the catalog response. `status`
  is what a plain `mshub run` / `mshub start` call would do right now:

  | `status` | Color | Meaning | Example reason |
  |---|---|---|---|
  | `ready` | green | the container is up, the request is processed immediately | `running a job; new jobs are queued` |
  | `startable` | orange | not running but can be started now (cold start) | `stops idle sam3`, `built on first run` |
  | `blocked` | red | a plain call returns an admission error | `weights missing`, `no VRAM; --evict stops comfyui` |

- The VRAM verdict comes from the arbiter's eviction plan (without `--evict`) and has no side
  effects. If it would fit with `--evict`, the entry is still `blocked` and the reason says so:
  the flag shuts down an app the user has open.
- The CLI only draws: dot + reason in the `ls` table; bare `mshub` shows the same table with the
  VRAM line and a command hint (help is in `mshub --help`).

## Consequences

- The color and the actual behavior come from the same source; if the eviction rule changes, the
  colors change too.
- The ledger is kept with manifest estimates (0006): a process using the GPU outside mshub (a
  game, ComfyUI on Windows) is not visible, and an entry may still show green or orange.
- The catalog response grows a little; the weights and image checks were already done on every
  query.
