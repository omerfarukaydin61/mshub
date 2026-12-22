# CLAUDE.md

## What this repo is

`mshub-platform` is the single-repo orchestration umbrella for **mshub, a model and service
hub**. It runs the ML models and services on this machine from any folder through the `mshub`
CLI, in Docker containers that start on demand. The root holds **no** application code;
components are subdirectories of this repo (without their own `.git`): the platform's own parts
at the root (`mshub-hub`, `mshub-cli`, `mshub-docs`), the entries the hub serves under
`services/<name>/`.

## Docs: single source, read first

Purpose, scope, architecture, concepts, contracts, roadmap and decisions live in `mshub-docs/`;
this file is only an operating summary. In every session:

1. `mshub-docs/README.md` → `STATUS.md` → the active phase in the roadmap → the related docs.
2. Only tasks in the roadmap are done. Unplanned work enters the plan first; if it changes the
   scope, a contract or a decision, it needs user approval and a decision record first.
3. After every work step the task is ticked and `STATUS.md` is updated; if a contract or the
   architecture changed, its doc is fixed in the same piece of work. Moving to the next phase
   needs user approval.

**Languages (decision 0013):** everything in the repo is English. READMEs and `mshub-docs` also
exist in Turkish (`README.tr.md`, `mshub-docs/tr/`); update both languages in the same piece of
work. English wins if they differ. Commit messages are Turkish.

## Components (subdirectories of this repo)

| Path | Role | Stack | How it runs |
|---|---|---|---|
| `mshub-docs` | single-source documentation | markdown | — |
| `mshub-hub` | catalog, builds, lifecycle, GPU arbitration, jobs, idle reaping; the only process that talks to Docker | Python 3.12 / FastAPI + docker SDK | compose service, `127.0.0.1:${MSHUB_HUB_PORT}` |
| `mshub-cli` | the `mshub` command; thin HTTP client of the hub; agent skill (`skill/`) | Python / httpx2 + rich | `uv tool install` on the host |
| `services/echo` | CPU test entry; reference for the worker contract | Python / FastAPI | created by the hub |
| `services/sam3` | SAM 3.1 segmentation (GPU) | Python / PyTorch 2.10 cu128 (decision 0009) | created by the hub |
| `services/hunyuan3d` | image → 3D: shape Hunyuan3D-2.1, texture 2.0 (GPU) | Python / PyTorch (decision 0010) | created by the hub |
| `services/sam3d` | image + mask → 3D of the object, SAM 3D Objects (GPU; Phase 8, in progress) | Python / PyTorch 2.8 cu128 (decision 0012) | created by the hub |
| `services/comfyui` | runtime for the existing ComfyUI folder (GPU, UI on :8188) | Python / PyTorch 2.11 cu130 (decision 0008) | created by the hub |

**Entries (`echo`, `sam3`, `hunyuan3d`, `sam3d`, `comfyui`) are not compose services**: the hub
reads `services/<name>/mshub.yaml`, builds the image from that directory, and starts and stops
the container through the Docker API (`mshub-docs/decisions/0003`). A new model is a new
`services/<name>/` directory (Dockerfile + worker + `mshub.yaml`); the hub and the CLI do not
change.

Working in a component? Stay inside its directory: do not import another component's code or
reach into another directory by relative path. If both sides of a contract change together,
both of them and the related doc go into the same commit.

## Contract surface (`mshub-docs/03-contracts.md`)

- **Manifest** `services/<name>/mshub.yaml`: written by the entry; read by the hub (`/src`, read-only) and the CLI (through the hub API).
- **Worker contract**: hub → model entry: `GET /healthz`, `POST /api/infer` (multipart → zip).
- **Hub API**: CLI → hub: `http://127.0.0.1:${MSHUB_HUB_PORT}` (`/healthz`, `/api/*`).
- **Job results** `MSHUB_JOBS_HOST_DIR` → `/app/jobs`: written only by the hub.
- **HF hub cache** `MSHUB_MOUNT_HF_CACHE`: written by the user (`hf download`); read-only for the hub and the entries. The HF home (token) is never mounted.
- **Docker**: network `${MSHUB_NETWORK}`, containers `mshub-<name>`, labels `io.mshub.*`.

## Running the whole platform

```bash
cp .env.example .env            # then edit the host paths
make build                      # build the hub from source and start it (override active)
make ps && make logs
curl 127.0.0.1:7700/healthz
```

Compose has **no defaults**: every variable is `${VAR:?...}`, and a missing or empty value stops
the command. Only `MSHUB_MOUNT_COMFYUI_*` may be empty (`${VAR?...}`; the line must still be
there): `comfyui` then shows as `blocked` and the rest works. `.env.example` is the complete list
of keys; update it when you add a variable. The hub holds the Docker socket; its port is published
on `127.0.0.1` only and is never exposed elsewhere.

## Per-component development

```bash
make test                     # unit tests of the hub, the entries and the CLI
make test-integration         # runs the hub against real Docker (copies of echo; needs Docker + the mshub network)
make validate-manifests       # services/*/mshub.yaml → the hub's manifest model
make schema                   # when the manifest model changes: mshub-docs/schemas/manifest.schema.json
cd mshub-hub && uv sync && uv run pytest
cd services/echo && uv sync && uv run pytest
cd mshub-cli && uv sync && uv run pytest     # against a fake hub (httpx2 MockTransport)
uv tool install --editable ./mshub-cli       # the mshub command on the host; MSHUB_URL is a user env variable
make install-skill                           # mshub-cli/skill/SKILL.md → ~/.claude/skills/mshub (for agents)
```

If the manifest format changes: the model (`mshub-hub/src/mshub_hub/manifest.py`) + `make schema` +
the affected manifests + 03 §1 go into the same commit.

## Editing notes

- Single git repo: no `git init` in component directories; experiment projects are created
  outside this directory. Temporary files go under `.tmp/<task>/` (gitignored) and are deleted
  when the task is done.
- No backward compatibility: when an endpoint, field, env variable or path changes, the old one is
  removed in the same commit.
- Model library APIs are checked against current docs before writing code.
- GPU: RTX 50 series (`sm_120`) needs PyTorch built for CUDA ≥ 12.8
  (`mshub-docs/06-environment.md`). Absolute host paths and personal information are never written
  to the repo; they stay in `.env`.
