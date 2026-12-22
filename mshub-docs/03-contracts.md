# Contracts

Every surface the components talk over. Terms are in [02-concepts.md](02-concepts.md).

1. Manifest (`mshub.yaml`)
2. Worker contract (hub → model entry)
3. App contract (hub → app entry)
4. Hub HTTP API (CLI → hub)
5. CLI surface (user → CLI)
6. Docker conventions (names, labels, network)
7. Environment variables
8. Versioning and compatibility

## 1. Manifest (`mshub.yaml`)

It sits at the root of every entry directory (`services/<name>/`). The hub validates it with a
pydantic model in `mshub-hub` (`mshub-hub/src/mshub_hub/manifest.py`); that model is the single
source of truth. Its JSON Schema is generated into
[schemas/manifest.schema.json](schemas/manifest.schema.json) by `make schema` (never edited by
hand); manifests are checked with `make validate-manifests`. An invalid manifest does not break
the catalog: the entry shows up in `mshub ls` with state `invalid` and its error.

```yaml
name: sam3                     # = directory name (services/sam3); [a-z][a-z0-9-]*
kind: model                    # model | app
version: 0.1.0                 # image tag: mshub-sam3:0.1.0
title: SAM 3.1 — prompt-driven concept segmentation
summary: Segments every instance of a concept in an image from a text or example box prompt.
description: |                 # long help, markdown; shown by `mshub info`
  …
tags: [segmentation, image]

gpu: true                      # request all GPUs (Docker device request)
vram_gb: 6                     # used by the arbiter; measured per entry
port: 8000                     # container port of the worker / app UI
idle_timeout: 10m              # duration | never   (apps: default never)
startup_timeout: 5m            # maximum time from creation to healthz 200

weights:                       # checked in the HF cache; mshub never downloads
  - repo: facebook/sam3.1
    allow_patterns: [sam3.1_multiplex.pt]   # optional, becomes --include in the hf command

mounts:
  - name: hf_cache             # host path from MSHUB_MOUNT_HF_CACHE (HF hub cache)
    target: /hf/hub
    mode: ro                   # ro | rw
  # - volume: mshub-comfyui-venv   # named Docker volume instead of a host path
  #   target: /venv

env:                           # fixed env of the container (no secrets)
  HF_HUB_CACHE: /hf/hub
  HF_HUB_OFFLINE: "1"
  MSHUB_SAM3_REPO: facebook/sam3.1

params:                        # models only
  - name: image
    type: file                 # file|string|int|float|bool|enum|floats|json
    required: true
    help: Input image (jpg, png, webp)
  - name: prompt
    type: string
    help: Concept to segment, e.g. "yellow school bus"
  - name: threshold
    type: float
    default: 0.5
    help: Minimum instance score

outputs:                       # documentation only
  - path: result.json
    help: Instances with box, score and mask file name
  - path: masks/*.png
  - path: overlay.png

ui:                            # apps only
  host_port: 8188              # published on 127.0.0.1
  path: /                      # health probe + address path

examples:
  - cmd: mshub run sam3 --image street.jpg --prompt "car"
    help: All cars in the image
```

Rules:
- `name` equals the name of the entry directory (`services/<name>/`); `version` is the image tag.
- The name `hub` is reserved. Parameter names cannot clash with CLI flags (`out`, `keep`,
  `evict`, `wait`, `json`, `help`). The hub sets the `MSHUB_WORKER_PORT` env variable; a manifest
  cannot.
- With `gpu: true`, `vram_gb > 0`; with `gpu: false`, `vram_gb: 0`. `kind: app` requires `ui` and
  has no parameters; only apps have `ui`.
- Default idle timeout: `10m` for models, `never` for apps. `startup_timeout` cannot be `never`.
- A `file` parameter is uploaded as a multipart part named after the parameter.
- Manifests contain no host paths and no secrets.
- Durations: `<n>s|m|h` or `never`.

## 2. Worker contract (hub → model entry)

The container listens on `0.0.0.0:${MSHUB_WORKER_PORT}` (the hub sets it to `port` from the
manifest). Logs go to stdout/stderr. It shuts down within 10 s of `SIGTERM`.

| Method and path | Request | Response |
|---|---|---|
| `GET /healthz` | — | `200 {"status":"ready"}` once the model is loaded; before that `503 {"status":"loading","message":…}`. It must answer while loading too |
| `POST /api/infer` | `multipart/form-data`: the `params` part = a JSON object; one part per `file` parameter, field name = parameter name, the original file name is kept | `200 application/zip`; `4xx` / `5xx` `application/json {"error": "<message>"}` |

The result zip:
- always contains `result.json` (a worker-defined object; at least `{"outputs": [<paths>]}`),
- plus the output files at the paths documented by the manifest.

Rules:
- One request at a time; the hub queues them. A concurrent second request may get `409`.
- The hub sends multipart even when there are no file parameters (`params` is a part without a
  file name).
- The multipart part limit must be high enough for large files: in Starlette/FastAPI the default
  `max_part_size` of `request.form()` is 1 MB; the reference implementation (`services/echo`)
  raises it to 1 GB.
- Parameters arrive validated by the hub and with defaults filled in. The worker still rejects
  semantically wrong input with `400` and a message the CLI will print.
- The worker writes only to `/tmp` and reads weights only from the mounted paths
  (`HF_HUB_OFFLINE=1`: a missing file is an error, never a download).
- `4xx` = the user's input; `5xx` = the model failed. In both cases the container stays up.
  A crash (the container exiting) puts the entry into `error`.

## 3. App contract (hub → app entry)

- It serves its UI on `0.0.0.0:${MSHUB_WORKER_PORT}` (the hub sets it to `port` from the
  manifest); the hub publishes it on `127.0.0.1:<ui.host_port>`.
- Health: `GET <ui.path>` on the container port returns `200` (the hub probes until
  `startup_timeout` expires).
- No jobs; the hub sends no requests other than the health probe.

## 4. Hub HTTP API (CLI → hub)

Base address `http://127.0.0.1:${MSHUB_HUB_PORT}`. JSON unless stated otherwise. FastAPI also
serves the generated OpenAPI at `/openapi.json`. Errors: `{"code": "<code>", "error": "<message>",
"hint": "<what to do>"}`; the same object is written to the `error` field of jobs.

| Method and path | Purpose | Response |
|---|---|---|
| `GET /healthz` | the hub is up | `200 {"status":"ok","version":…}` |
| `GET /api/catalog` | all entries | `[{name, kind, version, title, summary, tags, state, availability, weights: "present"\|"missing"\|"n/a", vram_gb}]`; invalid manifest: `{name, state: "invalid", error, availability}` |
| `GET /api/catalog/{name}` | one entry | full manifest + `state`, `availability`, `weights` (`[{repo, present, command}]`, `command` = `hf download …`), `image`, `idle_seconds` |
| `POST /api/entries/{name}/build` | build the image (`?clean=true` first stops the entry and deletes its named volumes) | `202 {"job_id"}` — a build is a job without a result (`kind: "build"`); `message` is the last build line |
| `POST /api/entries/{name}/start` | make sure it is up (builds if needed); optional body `{"keep": "30m", "evict": bool, "wait": bool}` | `200 {"state", "url"}` (`url` is set only for apps) — returns once `ready` |
| `POST /api/entries/{name}/stop` | stop and remove the container (`409 entry_busy` if `busy`) | `200 {"state"}` (`built`) |
| `GET /api/entries/{name}/logs?tail=200&follow=false` | container logs; `follow=true` streams new lines after the last ones until the container stops; if the container was removed after an error, the stored last lines | `text/plain` |
| `GET /api/ps` | entries that have a container | `{"entries": [{name, kind, state, since, last_used, idle_timeout, idle_left, vram_gb, url, error}], "vram_used_gb", "vram_budget_gb"}` |
| `POST /api/jobs` | new job: multipart `entry`, `params` (JSON object), file parts (field name = parameter); optional `keep`, `evict`, `wait` (`true`/`false`) | `202 {"job_id"}`; a parameter error returns `400 bad_params` immediately |
| `GET /api/jobs/{id}` | job status | `{id, entry, kind, state, message, error, params, files, created_at, started_at, finished_at, result_size}` |
| `GET /api/jobs/{id}/result` | result | `application/zip` (`404 no_result` until `done`) |
| `DELETE /api/jobs/{id}` | cancel a queued job / delete a finished job with its result | `200 {"deleted": bool, "job"}`; running job `409 job_running` |

`availability` = `{"status": "ready"|"startable"|"blocked", "reason": <text | null>}`: what a
plain `run` / `start` (without `--evict` and `--wait`) does right now (02, decisions/0011).
The VRAM verdict comes from the arbiter's eviction plan and has no side effects.

Error codes (`code`) and the CLI exit code (§5):

| Code | When | CLI |
|---|---|---|
| `bad_params`, `bad_input` | the hub rejected a parameter / the worker returned `4xx` | 2 |
| `weights_missing` | weights are not in the HF cache; hint: the `hf download …` command(s) | 4 |
| `vram_busy` | not enough VRAM; the message says who holds how much, hint `--evict` / `--wait` | 4 |
| `mount_missing` | the `MSHUB_MOUNT_<NAME>` env of a mount in the manifest was not given to the hub or is empty | 4 |
| `build_failed` | the build failed; the message is the last lines of the build output | 5 |
| `start_timeout`, `start_failed`, `crashed` | did not become healthy / could not be created / exited; hint `mshub logs <name>` | 5 |
| `infer_failed` | the worker returned `5xx` or could not be reached; the entry stays `ready` | 5 |
| `hub_restarted` | the hub restarted while the job was running | 5 |
| `not_found`, `job_not_found`, `no_result`, `invalid_manifest`, `not_a_model`, `entry_busy`, `job_running`, `not_running` | HTTP errors returned at request time (`404` / `409` / `400`) | 2 |

## 5. CLI surface (user → CLI)

```
mshub                                    status table (ls) + command hint; help: mshub --help
mshub ls [--tag T]                       catalog table: colored status + reason, VRAM line
mshub info <name>                        full help (from the manifest) + weights status
mshub run <name> [--<param> VALUE …] [--out DIR] [--keep DURATION] [--evict] [--wait] [--json]
mshub run <name> --help                  the entry's parameters as flags
mshub open <name> [--keep DURATION] [--evict] [--wait] [--no-browser]
mshub start <name> [--keep DURATION] [--evict] [--wait]
mshub stop <name>
mshub ps                                 running entries, idle time left, VRAM ledger
mshub logs <name> [-f] [--tail N]
mshub build <name> [--clean]
mshub docs [--out FILE]                  the whole catalog as one markdown help document (default stdout)
```

- The status dot is the hub's `availability`: green `ready`, orange `startable`, red `blocked`,
  with the reason next to it. `info` and `docs` print the same label on the `status:` line.
- The hub address comes from the `MSHUB_URL` user env variable on the host; it has no default. If
  it is not set, the CLI exits with `2` and prints how to set it.
- `run` flags are built from the parameter types: `bool` → `--<name>` / `--no-<name>`; `enum` →
  only `choices`; `floats` → `10,20,30,40` or space-separated values; `json` → JSON text or
  `@file.json`; `file` → a path (the CLI uploads it, the name is kept). A parameter that is not
  given is not sent; the hub fills in its default. Abbreviated flags are not accepted.
- `--out` defaults to the current folder and is created if it does not exist. Existing files are
  never overwritten: if any path in the zip already exists in `--out`, the result is extracted
  under `<out>/<entry>-<short-id>/` (short ID: the last 8 characters of the job ID, in lower
  case). A zip path that leaves the target is rejected (`5`).
- After extracting the result, the CLI deletes the job from the hub (`DELETE /api/jobs/{id}`);
  `MSHUB_JOB_RETENTION` is only for results that were not downloaded.
- Ctrl+C while waiting for a job: a queued job is cancelled; a running job continues in the hub
  (a running job cannot be stopped). Exit `130`.
- `open` / `start`: if there is no image and the weights are complete, the build job is shown
  with its progress first, then the entry is started (`POST …/start`). `open` opens the address
  in the default browser; `open` on a model is a usage error.
- Exit codes: `0` ok, `2` usage / bad parameter, `3` hub unreachable
  (hint: `make up`), `4` admission error (weights, VRAM, mount), `5` job failed,
  `130` Ctrl+C. The mapping of hub error codes is in the table in §4.
- Progress and errors go to stderr, results to stdout. In a terminal, progress is a one-line
  indicator; without a terminal (pipe, agent) one line is printed per state change (except
  build lines). `--json` prints
  `{"job": <job status object>, "out": <folder | null>, "files": [<paths>]}` to stdout
  (escaped to ASCII; paths are absolute and separated by `/`); it is printed even if the job fails.

## 6. Docker conventions

| Item | Value |
|---|---|
| Image | `mshub-<name>:<manifest version>`; built locally by the hub, labeled `io.mshub.entry=<name>`. After a successful build the entry's other images (old versions, dangling ones) are deleted; images in use are skipped |
| Container | `mshub-<name>` (one per entry) |
| Network | `mshub` (user-defined bridge, created by compose; the hub and all entries) |
| Labels | `io.mshub.managed=true`, `io.mshub.entry=<name>`, `io.mshub.kind=model\|app`, `io.mshub.idle_timeout=<seconds\|never>`, `io.mshub.vram_gb=<n>`, `io.mshub.started_at=<iso>` |
| GPU | Docker device request `count=-1, capabilities=[["gpu"]]` (= `--gpus all`) |
| Restart | none — a crashed entry stays in `error` until the next start |

## 7. Environment variables

None of them has a default in compose ([05-working-rules.md](05-working-rules.md)); the full
list is in `.env.example`. The three `MSHUB_MOUNT_COMFYUI_*` may be left empty (the line must
still be there): `comfyui` becomes `blocked`, other entries are not affected. The others cannot
be empty.

| Variable | Used by | Meaning |
|---|---|---|
| `MSHUB_HUB_TAG` | compose (versions.env) | hub image tag |
| `REGISTRY` | compose (versions.env) | optional image registry prefix; empty = local |
| `MSHUB_HUB_PORT` | compose, hub | API port; the same in the container and on the host, published only on `127.0.0.1` |
| `MSHUB_JOBS_DIR`, `MSHUB_SRC_DIR`, `MSHUB_HF_CACHE_DIR` | hub | paths inside the container (`/app/jobs`, `/src`, `/hf/hub`); fixed in compose, not in `.env` |
| `MSHUB_SRC_HOST_DIR` | compose → hub and `hub-test` `/src` (ro) | repo root; manifests + build contexts (+ integration tests) |
| `MSHUB_JOBS_HOST_DIR` | compose → hub `/app/jobs` | job results |
| `MSHUB_JOB_RETENTION` | hub | e.g. `24h` |
| `MSHUB_VRAM_BUDGET_GB` | hub | GPU memory the hub may hand out |
| `MSHUB_REAP_INTERVAL` | hub | e.g. `30s` |
| `MSHUB_NETWORK` | compose, hub | `mshub` |
| `MSHUB_MOUNT_HF_CACHE` | hub → entries; compose → hub `/hf/hub` (ro) | host path of the HF hub cache (`…/huggingface/hub`). Not the HF home; the token file is never mounted |
| `MSHUB_MOUNT_COMFYUI_SRC` | hub → comfyui | optional; the ComfyUI folder (code, custom nodes, `user/`, `input/`, `output/`) |
| `MSHUB_MOUNT_COMFYUI_MODELS` | hub → comfyui | optional; the ComfyUI models folder |
| `MSHUB_MOUNT_COMFYUI_WORKFLOWS` | hub → comfyui | optional; the ComfyUI workflows folder (read-only) |
| `MSHUB_URL` | CLI (host env) | hub base address |

The hub passes the host paths in `MSHUB_MOUNT_*` to the Docker API unchanged as bind sources; the
format is `C:/Users/…` ([06-environment.md](06-environment.md)).

## 8. Versioning and compatibility

- The hub API is unversioned (a single consumer, same repo). A change in the API, the worker
  contract or the manifest format updates the hub, the CLI, every affected entry and this
  document **in the same commit**. The old form is removed; there is no compatibility layer
  ([05-working-rules.md](05-working-rules.md#compatibility-policy)).
- Components are released with `<component>/vX.Y.Z` tags; entry image tags come from `version`
  in the manifest.
