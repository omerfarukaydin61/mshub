# mshub-hub

English · [Türkçe](README.tr.md)

Catalog, builds, lifecycle, GPU arbitration, jobs and idle reaping. The only process that
talks to Docker. Architecture and contracts: [../mshub-docs/01-architecture.md](../mshub-docs/01-architecture.md),
[../mshub-docs/03-contracts.md](../mshub-docs/03-contracts.md).

Language / framework: Python 3.12, FastAPI, docker SDK, httpx2, pydantic (`uv`). Entry images are
built by the docker CLI + buildx inside the image (BuildKit).

## Modules (`src/mshub_hub/`)

| Module | Role |
|---|---|
| `config.py` | env → `Settings`; a missing or invalid env variable stops startup |
| `manifest.py`, `schema.py` | manifest model, validator, JSON Schema |
| `catalog.py` | discovery of `services/*/mshub.yaml` (reload by mtime), weights presence |
| `docker_backend.py` | the single gateway to Docker: builds (CLI), running, logs, volumes |
| `supervisor.py` | entry state and availability (decisions/0011), start + health, VRAM arbiter and LRU eviction, idle reaping, adoption |
| `jobs.py`, `params.py` | job queue (FIFO per entry), forwarding to the worker, result storage, parameter validation |
| `app.py` | HTTP API (03 §4) |

## Running

```bash
uv sync
uv run pytest                # unit tests (with fake Docker and workers)
make -C .. test-integration  # integration tests against real Docker (in a container)
make -C .. build             # from the umbrella: build the image + bring it up with compose
curl 127.0.0.1:7700/healthz
```

The integration tests live in `tests/integration/` with the `integration` marker and are
skipped by `uv run pytest`. The compose service `hub-test` (`--profile test`) runs them on the
`mshub` network in a container with the Docker socket mounted; it builds and runs `itest-*`
copies of `services/echo` and deletes them at the end.

## Environment variables

All of them come from `docker-compose.yml`; there are no defaults, and the hub does not start if
one is missing. An empty `MSHUB_MOUNT_*` counts as not set: an entry that needs it becomes
`blocked`.

| Variable | Example | Description |
|---|---|---|
| `MSHUB_HUB_PORT` | `7700` | listening port (container = host, 127.0.0.1 only) |
| `MSHUB_JOBS_DIR` | `/app/jobs` | job directories (`job.json`, inputs, `result.zip`); written by the hub |
| `MSHUB_SRC_DIR` | `/src` | repo root, read-only: manifests + entry build contexts |
| `MSHUB_HF_CACHE_DIR` | `/hf/hub` | HF hub cache, read-only: weights presence check |
| `MSHUB_JOB_RETENTION` | `24h` | how long finished jobs are kept (`never` = not deleted) |
| `MSHUB_VRAM_BUDGET_GB` | `15` | GPU memory the hub can hand out (GB) |
| `MSHUB_REAP_INTERVAL` | `30s` | interval of the idle reaper and the retention cleanup |
| `MSHUB_NETWORK` | `mshub` | docker network of the hub and the entries |
| `MSHUB_MOUNT_<NAME>` | `MSHUB_MOUNT_HF_CACHE=C:/Users/<user>/.cache/huggingface/hub` | host path of the manifest mount `name: <name>`; passed to Docker as the bind source |

Compose currently provides four mounts: `MSHUB_MOUNT_HF_CACHE`, `MSHUB_MOUNT_COMFYUI_SRC`,
`MSHUB_MOUNT_COMFYUI_MODELS`, `MSHUB_MOUNT_COMFYUI_WORKFLOWS`; the ComfyUI ones may stay empty in
`.env`. The hub reads every env variable with the `MSHUB_MOUNT_` prefix; a new mount is added to
`.env.example` + `docker-compose.yml`, and the hub code does not change.

## Endpoints

[03-contracts.md §4](../mshub-docs/03-contracts.md#4-hub-http-api-cli--hub); live
OpenAPI: `http://127.0.0.1:7700/docs`.
