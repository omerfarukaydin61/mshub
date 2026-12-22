# Concepts

## Core concepts

### Entry

Anything the hub can run: a model or an app. It is identified by a **name**
(`[a-z][a-z0-9-]*`, e.g. `sam3`) that is unique in the catalog. The name `hub` is reserved.

- **Producer:** a component directory `services/<name>/` containing an `mshub.yaml`.
- **Consumer:** the hub (catalog, lifecycle), the CLI (help, argument parsing).
- **Lifecycle (entry state):**

```
absent ──build──▶ built ──start──▶ starting ──healthz 200──▶ ready ⇄ busy
   ▲                ▲                  │                       │
   │                └──── stopping ◀───┴── idle timeout / stop / eviction
   └── image deleted                   └──▶ error (did not start, crashed)
```

| State | Meaning |
|---|---|
| `absent` | manifest exists, image not built |
| `built` | image exists, no container |
| `starting` | container created, health probe not yet 200 (the model is loading) |
| `ready` | healthy, no running job |
| `busy` | a job is running on it (never evicted, never reaped) |
| `stopping` | stop requested, container being removed |
| `error` | the container exited or never became healthy; the last log lines are kept for `mshub ps` |
| `invalid` | the manifest is invalid; shown in the catalog with its error, cannot be started |

- **Availability:** separately from the state, the hub says for each entry what a plain
  `run` / `start` call would do right now
  ([decisions/0011](decisions/0011-hub-computes-availability.md)):
  `ready` (processed immediately) · `startable` (cold start; the reason says e.g. which idle
  model will be evicted) · `blocked` (returns an admission error; the reason is weights, a
  mount, VRAM, the last start failure or an invalid manifest). The CLI shows this as a green /
  orange / red dot.

### Model (entry kind `model`)

An entry that serves **jobs** over the worker contract: parameters and files go in, a zip of the
outputs comes out. It has an idle timeout and can be evicted while idle. Examples: `sam3`,
`hunyuan3d`, `echo`.

### App (entry kind `app`)

An entry that serves a **web UI** the user opens in the browser. The hub only starts it, probes
its health and stops it; it has no jobs. Its idle timeout is `never` by default.
It is not evicted unless the user passes `--evict`. Example: `comfyui`.

### Manifest

An entry's `mshub.yaml` file: name, kind, version, help texts, GPU and VRAM estimate, ports,
mounts, env, weights, parameters, outputs, examples. It is the **only** description of how an
entry runs; the hub and the CLI derive everything from it. Format:
[03-contracts.md](03-contracts.md#1-manifest-mshubyaml).

### Worker

The process in a model entry's container that implements the worker contract (`GET /healthz`,
`POST /api/infer`). It loads the model once at startup, then serves jobs one at a time.

### Job

A single inference request on a model.

- **Fields:** `id` (ULID), `entry`, `params` (JSON), input file names, `state`,
  `message` (human-readable progress), `created_at`, `started_at`, `finished_at`, `error`.
- **Producer:** the CLI (`POST /api/jobs`). **Executor:** hub → worker.
- **Lifecycle:** `queued → building → starting → running → done | error | cancelled`
  (`building` and `starting` are skipped if the entry is already up).
- **Result:** a zip stored by the hub; deleted after `MSHUB_JOB_RETENTION`.

### Parameter (param)

A single input of a model, defined in the manifest: `name`, `type`, `required`, `default`,
`help`, optional `choices`. In the CLI it becomes the flag `--<name>`. Types: `file`, `string`,
`int`, `float`, `bool`, `enum`, `floats` (a list of numbers, e.g. a box `x1,y1,x2,y2`; separated
by commas or spaces in the CLI), `json`. `file` parameters are uploaded; the others go in the
params JSON.

### Mount

A host resource an entry needs, declared in the manifest by **symbolic name** (`hf_cache`,
`comfyui_src`, …) with a container target and a mode. The hub resolves the name to a host path
from the `MSHUB_MOUNT_<NAME>` env variable (upper case); this is why manifests contain no host
paths. Instead of a host path, a mount can also be a **named Docker volume**
(`volume:`).

### VRAM budget

`MSHUB_VRAM_BUDGET_GB`: the GPU memory the hub may hand out. Every GPU entry declares `vram_gb`
(an estimate measured once per entry). The total of the running entries never exceeds the
budget.

### Idle timeout

How long a model stays up after its last job finishes. It comes from the manifest and can be
overridden per call with `--keep <duration>` (valid until the entry stops). Durations: `90s`,
`10m`, `2h`, `never`.

### Eviction

Stopping an idle (`ready`) entry to free VRAM for another one, least recently used first. Busy
entries are never evicted; apps only with `--evict`.

### Weights

The model files an entry needs, declared as Hugging Face repo IDs (with optional
`allow_patterns`). They count as **present** if the HF cache holds a non-empty snapshot for the
repo.

## Terms

| Term | Meaning |
|---|---|
| hub | the `mshub-hub` service |
| catalog | the set of entries the hub finds from the manifests |
| cold start | a call that has to start (and perhaps build) the entry first |
| warm call | a call to an entry that is already `ready` |
| adoption (adopt) | the hub taking over management of an already running mshub container after a restart |
| HF cache | the Hugging Face hub cache directory (`…/huggingface/hub`) |
| host path | a path on the Windows host, in the form Docker Desktop accepts for a bind mount |
