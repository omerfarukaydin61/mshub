# Status

Last updated: 2026-12-22

## Active phase

**Phase 8: sam3d entry (SAM 3D Objects)** 🟨 (2026-12-22, user request). The weights are gated;
the image and worker are ready (21 tests with a fake model); the real trial is waiting for the
weights. Pending work sits in the backlog at the end of 04; nothing there is started before it
is moved into a phase.

## Recently done

- **Phase 9 finished (2026-12-22):** the repo is in English; READMEs and docs also exist in
  Turkish (`README.tr.md`, `mshub-docs/tr/`, decision 0013). Details:
  [04-roadmap.md](04-roadmap.md#phase-9--english-repo-with-a-turkish-option), Outcome.
- **Git remote opened (2026-12-22):** on GitHub, `main` pushed; the repo is public (user
  decision). The repo uses the SHA-256 object format (the remote was created that way); history
  was converted, contents and dates are unchanged.
- **Repo prepared for other machines (2026-12-22):** personal paths were removed from the docs,
  the CUDA extensions are built for RTX 20–50, `.gitattributes` was added, the ComfyUI paths
  became optional (if empty, only `comfyui` cannot start); the code of the `sam3d` entry is in
  the repo, its live trial is waiting for the weights (Phase 8).
- **Phase 7 finished, commit `v0.0.8` (2026-12-22)**. Details:
  [04-roadmap.md](04-roadmap.md#phase-7--status-display--agent-skill), Outcome.
  - The hub's catalog response has `availability` (decision 0011); bare `mshub` and `ls` show
    every entry as green `ready` / orange `startable` / red `blocked`, with the reason.
  - `mshub-cli/skill/SKILL.md` + `make install-skill`; an agent that read only the skill
    produced a mask with sam3 without being given a model name.
  - `--json` paths are absolute; without a terminal, progress is printed line by line.
- **Phase 6 finished, commit `v0.0.7` (2026-12-22)**. Details:
  [04-roadmap.md](04-roadmap.md#phase-6--hunyuan3d-entry), Outcome.
  - `services/hunyuan3d`: shape with Hunyuan3D-2.1, texture 2.0 with `--texture` (decision
    0010); torch 2.11.0+cu130, `custom_rasterizer` is built for `sm_120` in a separate stage.
  - Live: warm without texture ~35 s (VRAM ~8.7 GB), warm with texture ~75 s (VRAM ~11.2 GB);
    the shape and texture models swap places on the GPU.
  - Hub: the `hf download` hint repeats `--include` when there are several patterns.
- **Phase 5 finished, commit `v0.0.6` (2026-12-21)**. Details:
  [04-roadmap.md](04-roadmap.md#phase-5--comfyui-entry), Outcome.
  - `services/comfyui`: the ComfyUI folder on the host (rw), the models (ro) and the workflows
    (ro, requested by the user) are mounted; the image has torch 2.11.0+cu130, the Python
    dependencies live in the `mshub-comfyui-venv` volume and are installed only when the
    requirements change.
  - Moved from cu128 to cu130: onnxruntime-gpu needs CUDA 13 (DWPose was falling back to the
    CPU), and ComfyUI printed a slowness warning for CUDA < 13.
  - Live: first start 172–176 s, later ones 17–23 s; all node types of the workflow are loaded;
    no change in the Windows folder beyond what ComfyUI itself writes.
- **Phase 4 finished, commit `v0.0.5` (2026-12-21)**. Details:
  [04-roadmap.md](04-roadmap.md#phase-4--sam3-entry), Outcome.
  - The cache held `facebook/sam3.1`. Decision 0009: the image path of the official `sam3`
    package, without points (the user's choice); torch 2.10.0+cu128.
  - `services/sam3` worker, manifest, 19 tests. Live: cold 39–52 s, warm overhead
    560–620 ms, peak VRAM ≈ 5.5 GB, VRAM was freed after going idle.
  - While measuring: single-entry status in the hub went from 310 to 40 ms (`image_exists`);
    CLI polling got faster; the CLI's encoding error for `--help` to `NUL` was fixed.
- **Phase 3 finished, commit `v0.0.4` (2026-12-21)**. Details:
  [04-roadmap.md](04-roadmap.md#phase-3--cli--walking-skeleton), Outcome.
  - `mshub` installed on the host (`uv tool install --editable`), `MSHUB_URL` as a user env var.
  - All commands; flags from the manifest; result extraction that never overwrites; error →
    exit code.
  - Log streaming in the hub (`?follow=true`). CLI 31 + hub 76 tests green; the criteria were
    verified live.
- **Phase 2 finished, commit `v0.0.3` (2026-12-21)**. Details:
  [04-roadmap.md](04-roadmap.md#phase-2--hub), Outcome.
  - Hub: catalog, build (docker CLI + buildx), lifecycle, VRAM arbiter and LRU eviction, job
    queue, idle reaper, adoption, all endpoints in 03 §4.
  - 75 unit + 7 integration tests green; warm echo round trip on the live hub is 61–74 ms.
  - 03 was clarified: error `code`s and their CLI exit mapping, the `ps` format, image names.
- **Phase 1 finished, commit `v0.0.2`; Phase 0 finished, commit `v0.0.1` (2026-12-21).**

## Next step

1. **User:** access to `facebook/sam-3d-objects` + `hf download facebook/sam-3d-objects
   --include "checkpoints/*"` and `hf download Ruicheng/moge-vitl`.
2. Phase 8: once the weights are there, the model layer (moving models onto the GPU one at a
   time) is tried against `pipeline.yaml`, peak VRAM is measured, and `vram_gb` in the manifest
   is corrected.

## Deferred

- CI job (04, backlog).

## Watch out

- The git repo uses the SHA-256 format: it cannot be pushed to a SHA-1 remote, and old git
  versions and tools without support for it cannot open the repo.
- The skill's source is `mshub-cli/skill/SKILL.md`; run `make install-skill` when it changes.
  When a new kind of capability (video, audio, …) is added, it also goes into the examples in
  the skill description (06).

- `hunyuan3d` depends on two upstream commits (2.1 `82920d6`, 2.0 `f8db630`) and on
  `transformers<5` (decision 0010, 06). If one of them changes, shape and texture are tried
  live together; if torch changes, the CUDA devel image of the `custom_rasterizer` stage moves
  to the same major version.
- Once texture has been used, `hunyuan3d` holds ~10 GB of RAM; the Docker VM it was tried on has
  24 GB. Running alongside comfyui can push it into swap (starts and swapping slow down).
- The hub mounts the Docker socket: it must never bind to anything but `127.0.0.1`.
- The HF home is never mounted (it contains the `token` file); only the `hub/` folder is.
- The ComfyUI folder is the user's live installation. mshub must not change any file there
  beyond what ComfyUI itself writes (outputs, nodes installed by the Manager).
- The GPU base must be CUDA ≤ 13.3 (driver ceiling); 13.4/13.5 images do not work.
- If Docker Desktop is updated, the `docker:<version>-cli` tag in `mshub-hub/Dockerfile` is
  moved to the engine version too (06-environment).
- A `--keep` given later to a running entry lives only in memory; if the hub restarts, the idle
  timeout from when the container was created comes back.
- The `comfyui` image has torch 2.11.0+cu130 (decision 0008); if ComfyUI or a node needs
  another torch version, `requirements-image.txt` changes and the constraints file is renewed
  with the image.
- Docker Desktop's build cache limit must be 150 GB (06). If Docker Desktop is reset or the
  setting is lost in an update, the pip layers of the large entries drop out of the cache (4–8 min).
- The `sam3` image does not use the shared torch base (decision 0009). If the `sam3` commit
  changes, the key compatibility of the 3.1 checkpoint is checked again (the worker exits at
  startup if it does not match).
- The hub sees `/src` read-only, and `.env` is there too. If a secret ever goes into `.env`, make
  sure the hub does not read it.

## Open questions

- None.
