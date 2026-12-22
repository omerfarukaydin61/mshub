# Architecture

## Overview

```
  any folder on the machine
  $ mshub run sam3 --image a.jpg --prompt car         $ mshub open comfyui
        │  HTTP  127.0.0.1:${MSHUB_HUB_PORT}                 │
        ▼                                                    ▼
 ┌──────────────────────── mshub-hub (always on, no GPU) ────────────────────────┐
 │ catalog (reads the */mshub.yaml files in the repo, read-only)                 │
 │ builder (docker build from the entry directory)                               │
 │ lifecycle (create container / wait for health / stop, adopt after a           │
 │   restart)                                                                    │
 │ GPU arbiter (VRAM budget, LRU eviction of idle models)                        │
 │ jobs (queue per entry, forward to worker, store zip result, retention)        │
 │ idle reaper (stops entries whose idle timeout has expired)                    │
 └──────────┬──────────────────────────────┬─────────────────────────────────────┘
            │ docker.sock (Docker API)     │ HTTP on the "mshub" docker network
            ▼                              ▼
   ┌─────────────────┐   ┌─────────────────────┐   ┌──────────────────────────────┐
   │ mshub-sam3      │   │ mshub-hunyuan3d     │   │ mshub-comfyui (app)          │
   │ worker, GPU     │   │ worker, GPU         │   │ GPU, UI → 127.0.0.1:8188     │
   │ /hf/hub (ro)    │   │ /hf/hub (ro)        │   │ mounts the ComfyUI folder    │
   └─────────────────┘   └─────────────────────┘   └──────────────────────────────┘
```

## Components

| Directory | Kind | Role | How it runs |
|---|---|---|---|
| [`mshub-hub`](../mshub-hub) | service | Catalog, builds, lifecycle, GPU arbitration, jobs, idle reaping. The only process that talks to Docker | compose service, always on |
| [`mshub-cli`](../mshub-cli) | host tool | The `mshub` command; a thin HTTP client of the hub; uploads inputs, downloads results, opens the browser | installed on the host with `uv tool install` |
| [`services/echo`](../services/echo) | model entry (CPU) | Test entry: returns the parameters and files it was given, can wait or fail on request. Exercises the whole lifecycle without a GPU or weights | created by the hub |
| [`services/sam3`](../services/sam3) | model entry (GPU) | SAM 3.1 segmentation | created by the hub |
| [`services/hunyuan3d`](../services/hunyuan3d) | model entry (GPU) | image → 3D: shape with Hunyuan3D-2.1, texture with Hunyuan3D-2.0 (decision 0010) | created by the hub |
| [`services/sam3d`](../services/sam3d) | model entry (GPU) | image + mask → 3D of the object, SAM 3D Objects (decision 0012; Phase 8, in progress) | created by the hub |
| [`services/comfyui`](../services/comfyui) | app entry (GPU) | ComfyUI runtime around the existing folder on the host | created by the hub |
| [`mshub-docs`](.) | docs | This document set | — |

### Why these boundaries

- **The hub is separate from the CLI.** Between two CLI calls something has to stay up to hold
  the idle timers, the job queue per entry and the VRAM ledger; the CLI process exits. Keeping
  this state in a service also prevents two terminals running `mshub` at the same time from
  both starting `sam3` or overfilling the GPU
  ([decisions/0002](decisions/0002-hub-daemon-and-cli.md)).
- **The CLI is on the host, not in Docker.** It has to read and write files in whatever folder
  the user is in and open the browser; a container would need the whole disk mounted. The CLI
  has no state and no business logic beyond building arguments from the manifest.
- **One component per model/app, all under `services/`.** The root holds only the platform's
  own parts (hub, CLI, docs); the entries the hub serves are collected in one folder, which is
  also what the catalog scans ([decisions/0003](decisions/0003-manifest-based-entries.md)).
  Each one has its own dependency stack (torch version, CUDA extensions, system libraries), and
  these must not leak into each other. Every image is built, versioned and broken
  independently. The hub does not import their code; it only reads the manifest file and talks
  over HTTP ([decisions/0003](decisions/0003-manifest-based-entries.md)).
- **Entries are not compose services.** Compose starts services on `up` and keeps them running.
  Entries have to start when a request arrives, stop when idle and be evicted for VRAM. The hub
  manages this lifecycle through the Docker API. The manifest is the only description of how an
  entry runs; there is no second copy in the compose file.
- **The `echo` entry exists** because the hub and the CLI must be developed and tested end to
  end within seconds, on the CPU and without weights: build → start → health → job → result →
  idle stop → eviction. It stays as the fixture for the hub's integration tests.
- **No shared worker library.** The worker contract is small (two HTTP endpoints); each worker
  implements it in a few dozen lines. A shared package would tie every worker image to a single
  version of it ([decisions/0007](decisions/0007-python-everywhere.md)).

### Dependency direction

```
mshub-cli ──HTTP──▶ mshub-hub ──Docker API──▶ Docker Desktop
                        │  ──HTTP (worker contract)──▶ model entries
                        │  ──reads (ro)──▶ */mshub.yaml, HF cache
                        └─ ──health probe──▶ app entries
```

Entries do not call the hub or each other. The CLI talks neither to Docker nor directly to an
entry. The only exception is the browser opening the UI address returned by the hub.

## Data flows

### `mshub run <model> …`

1. The CLI fetches the entry's manifest from the hub (`GET /api/catalog/<name>`) and builds its
   argument parser from `params`. `--help` ends here.
2. The CLI uploads `params` (JSON) and the file parameters (`POST /api/jobs`); the hub returns a
   job ID.
3. The hub puts the job in the entry's queue. If the entry is not running:
   a. if the weights are not in the HF cache → the job fails with the `hf download` command
      (before any build);
   b. if there is no image → it is built from the entry directory (job state `building`). The
      build is done by the docker CLI + buildx in the hub image (BuildKit): entry Dockerfiles
      use `RUN --mount=type=cache`, which the docker SDK's legacy builder does not support.
      After a successful build, the entry's old versions and dangling images are deleted;
   c. if the VRAM budget would be exceeded → idle models are evicted LRU; if that is still not
      enough, the job fails with a list of the holders (or waits, if the CLI passed `--wait`);
   d. the container is created on the `mshub` network, and the hub waits until `GET /healthz` = 200
      (state `starting`).
4. The hub forwards the job to the worker (`POST /api/infer`, multipart) and stores the returned
   zip in the jobs directory. The entry's idle timer restarts.
5. The CLI polls `GET /api/jobs/<id>` (printing state changes), then downloads
   `GET /api/jobs/<id>/result`, extracts it into `--out` (default: the current folder) without
   overwriting existing files, and deletes the job from the hub.

### `mshub open <app>`

If there is no image, the CLI first starts the build job and shows its progress (it skips this
if weights are missing; the hub refuses before building anyway). Then
`POST /api/entries/<name>/start`: the same as steps 3a–3d (publishing the port on
`127.0.0.1:<host_port>`). The hub returns the UI address and the CLI opens it in the default
browser. Apps have no jobs.

### Idle reaping and eviction

Every `MSHUB_REAP_INTERVAL`, the hub stops entries that are past `last_used + idle_timeout` and
have no running job. Eviction for VRAM uses the same stop path.
The default idle timeout of apps is `never`; they are stopped only by `mshub stop` or `--evict`
([decisions/0006](decisions/0006-gpu-sharing.md)).

### If the hub restarts

The hub keeps no database. At startup it lists the containers labeled `io.mshub.managed=true`
and adopts them: the entry name, start time and idle timeout come from the labels, and
`last_used` is set to now. Jobs running at the moment the hub stopped are lost; their CLIs get
an error.

## Data, state and cache

| What | Where (host) | Owner (writer) | Readers | Kind | Retention |
|---|---|---|---|---|---|
| Job results (zip) | `MSHUB_JOBS_HOST_DIR` → hub `/app/jobs` | hub | CLI over HTTP | reproducible output | deleted after `MSHUB_JOB_RETENTION` |
| Model weights | HF hub cache, `MSHUB_MOUNT_HF_CACHE` | **the user** (`hf download`) | hub (presence check), model entries | large cache | mshub never touches it |
| Repo (manifests, build contexts) | `MSHUB_SRC_HOST_DIR` → hub `/src` (ro) | developer (git) | hub | source | — |
| ComfyUI code, custom nodes, user data, outputs | `MSHUB_MOUNT_COMFYUI_SRC` | the user + ComfyUI(-Manager) | comfyui entry | user state | mshub never touches it |
| ComfyUI models | `MSHUB_MOUNT_COMFYUI_MODELS` | the user | comfyui entry (ro) | large cache | not touched |
| ComfyUI workflows | `MSHUB_MOUNT_COMFYUI_WORKFLOWS` | the user | comfyui entry (ro) | user data | not touched |
| ComfyUI Python environment | named volume `mshub-comfyui-venv` | comfyui entry | comfyui entry | rebuildable cache | deleted by `mshub build comfyui --clean` |
| State of running entries | container labels + hub memory | hub | hub | transient | rebuilt when the hub starts |

mshub owns no state that cannot be reproduced. If the jobs directory is lost, only results that
have not been downloaded yet are lost.

## Deployment topology

A single host ([06-environment.md](06-environment.md)). `docker compose up -d` starts only
`mshub-hub` (`restart: unless-stopped`; it comes back together with Docker Desktop). The hub
creates all entry containers on the user-defined `mshub` bridge network that compose creates.
Only two kinds of ports are opened on the host, both bound to `127.0.0.1`: the hub API and the
app UIs. Model workers publish no ports.

The hub mounts `/var/run/docker.sock`, which is equivalent to root access over Docker. Two
conditions make this acceptable: the hub listens only on `127.0.0.1`, and the machine has a
single user.
