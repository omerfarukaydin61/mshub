# services/echo

English · [Türkçe](README.tr.md)

Test entry (CPU): returns the parameters and input files in a zip; `sleep` and `fail` imitate a slow and a failing job. It is the fixture for the hub's integration tests and the reference implementation of the worker contract.

Kind: **model entry**. It is not a compose service; the hub builds, starts and stops it
according to `mshub.yaml` (image and container name `mshub-echo`; [../../mshub-docs/decisions/0003-manifest-based-entries.md](../../mshub-docs/decisions/0003-manifest-based-entries.md)).
Implemented in Phase 1 ([../../mshub-docs/04-roadmap.md](../../mshub-docs/04-roadmap.md)).

## Running

```bash
uv sync && uv run pytest                     # in this directory: unit tests
mshub info echo                              # through the hub (Phase 3)
mshub run echo --msg hello --file ./sample.txt
# trying it without the hub (delete the image afterwards):
docker build -t mshub-echo:dev .
docker run --rm -p 127.0.0.1:18000:8000 -e MSHUB_WORKER_PORT=8000 -e MSHUB_ECHO_LOAD_DELAY=2s mshub-echo:dev
```

When writing a new worker, `src/mshub_echo/app.py` in this directory is the skeleton to copy
(contract: [03-contracts.md §2](../../mshub-docs/03-contracts.md#2-worker-contract-hub--model-entry)).

## Environment variables

The hub provides them from the manifest when it creates the container.

| Variable | Example | Description |
|---|---|---|
| `MSHUB_WORKER_PORT` | `8000` | listening port |
| `MSHUB_ECHO_LOAD_DELAY` | `2s` | fake model load time (`/healthz` returns 503 during it) |

## Endpoints

- `GET /healthz` — 200 once the model is loaded, 503 before that.
- `POST /api/infer` — multipart `params` + files → zip ([03-contracts.md §2](../../mshub-docs/03-contracts.md#2-worker-contract-hub--model-entry)).
