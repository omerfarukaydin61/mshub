# Roadmap

**Flow:**
- Work stops at the end of every phase, the done criteria are verified and the "Outcome" is
  written. The next phase starts once the user approves.
- Work is done only from the tasks listed here. Work added later is labeled:
  **Added (user request, decision)** or **Proposed, awaiting the user's decision**.
- Phase status is marked here and in [STATUS.md](STATUS.md).

**Status marks:** ⬜ not started · 🟨 in progress · ✅ done

| Phase | Topic | Status |
|---|---|---|
| 0 | Decisions and skeleton | ✅ |
| 1 | Contracts + echo entry | ✅ |
| 2 | Hub | ✅ |
| 3 | CLI + walking skeleton | ✅ |
| 4 | sam3 entry | ✅ |
| 5 | comfyui entry | ✅ |
| 6 | hunyuan3d entry | ✅ |
| 7 | Status display + agent skill | ✅ |
| 8 | sam3d entry (SAM 3D Objects) | 🟨 |
| 9 | English repo with a Turkish option | ✅ |

Pending work is kept outside the phases, in the [backlog](#backlog) at the end.

---

## Phase 0 — Decisions and skeleton

**Goal:** the docs are approved and the umbrella repo is in place. The platform's two risky
assumptions are proven: GPU in a container, and a bind mount of a host path through the Docker
API.

**Tasks**
- [x] 00–06 and decisions 0001–0008 were presented to the user and approved.
- [x] Umbrella:
      - `docker-compose.yml` (hub only) and `docker-compose.override.yml` (build);
      - `versions.env`, `.env.example`, `.env` (gitignored);
      - `Makefile`, `CLAUDE.md`, `README.md`;
      - `.gitignore` (including `.tmp/`, `volumes/`);
      - `git init -b main`.
- [x] Component shells: `mshub-hub`, `mshub-cli`, `services/echo`, `services/sam3`,
      `services/hunyuan3d`, `services/comfyui`. Each has a README (role, env table),
      `.gitignore` and `.dockerignore` (the CLI has no `.dockerignore`).
- [x] Spike A — GPU: `docker run --rm --gpus all <pinned CUDA 12.8+ PyTorch image>
      python -c "import torch; print(torch.cuda.get_device_name(0), torch.cuda.get_arch_list())"`
      prints the RTX 5070 Ti and `sm_120`. The image tag is pinned in
      [06-environment.md](06-environment.md).
- [x] Spike B — Docker API from a container:
      - a throwaway Python container with `/var/run/docker.sock` mounted creates a container
        with `--gpus all` and a bind mount of the HF hub cache given as a host path;
      - the child container lists `/hf/hub`;
      - the accepted host path form is written to [06-environment.md](06-environment.md), and
        the (?) in [03-contracts.md](03-contracts.md#7-environment-variables) is removed.
- [x] **Added (moved up from Phase 2; the done criteria require `check_component` without an
      ERROR):** a minimal `mshub-hub` skeleton: `uv` project, `GET /healthz`, test, Dockerfile;
      it comes up from compose with `make build`.
- [x] `check_env_contract` and `docker compose config -q` are clean.
- [x] **User:** git remote decision → no remote for now (user decision, 2026-12-21).

**Done criteria**
- 0001–0008 are "accepted" in the decision table in the README.
- `docker compose --env-file versions.env --env-file .env config -q` exits with 0.
- `check_component` reports no ERROR (no nested `.git` in component directories). The reason for
  any remaining WARNING is written in the Outcome.
- The output of Spike A and Spike B is written in the Outcome; the images and containers they
  created are removed.

**Outcome (2026-12-21):**
- The docs were approved; at the user's request they moved to the Turkish template format, the
  umbrella moved to the home directory and the entries went under `services/<name>/`. Decisions
  0001–0008 were accepted.
- The umbrella was generated with `scaffold.py` and corrected to match the contracts:
  - a single `MSHUB_HUB_PORT`, only `127.0.0.1`;
  - the socket, `/src:ro`, `/hf/hub:ro` and `/app/jobs` in the hub;
  - the `mshub` network, `container_name: mshub-hub`.
- The entry and CLI shells were created by hand (they are not compose services; decisions/0003,
  0007). `git init -b main` was run; no commit.
- Hub skeleton: `uv run pytest` 1 test green, `ruff` clean. `make build` →
  `curl 127.0.0.1:7700/healthz` → `{"status":"ok","version":"0.1.0"}`; the port is only on
  `127.0.0.1:7700`; the socket, `/src` and `/hf/hub` are visible in the container.
- Spike A: `pytorch/pytorch:2.16.0-cuda13.2-cudnn9-runtime` → `torch 2.16.0+cu132`,
  RTX 5070 Ti `(12, 0)`, `sm_120` in the list, GPU matmul ok. The driver's CUDA ceiling is 13.3.
- Spike B: from inside a container, the docker SDK created a container with a GPU and an HF hub
  cache bind. All three forms, `C:/…`, `C:\…` and `/run/desktop/mnt/host/c/…`, worked;
  the child container saw the GPU and the 8 items in the cache.
- Checks:
  - `check_env_contract` clean; `docker compose config -q` 0; `check_docs` 0 errors, 0 warnings.
  - `check_component`: 0 ERRORs, 1 WARNING: "no CI job". Reason: there is no remote or registry
    yet (`ci: none`). The CI job is added when a remote is opened.
- Leftover cleanup:
  - the spike containers went away with `--rm`, the `python:3.12-slim` image was deleted (~130 MB);
  - the PyTorch base image was kept on purpose: it is the pinned GPU base of the entries.
- Remote: none for now (user decision); the CI job is added when a remote is opened. First
  commit `v0.0.1`.

---

## Phase 1 — Contracts + echo entry

**Goal:** the manifest format becomes executable (validated, schema exported) and one entry
implements the worker contract, so the hub can be written against something real.

**Tasks**
- [x] Manifest pydantic model in `mshub-hub` (`mshub_hub/manifest.py`), parsing of durations and
      parameter types. Unit tests for valid and invalid manifests (mshub-hub).
- [x] `make schema` generates `mshub-docs/schemas/manifest.schema.json` from the model;
      [03-contracts.md](03-contracts.md) links to it (mshub-hub, mshub-docs).
- [x] `echo` entry (services/echo):
      - `mshub.yaml` (CPU, `vram_gb: 0`);
      - FastAPI worker: `/healthz` (fake loading delay from env) and `/api/infer`
        (returns the parameters and input files in a zip; `sleep` and `fail` parameters to
        simulate slow and failing jobs);
      - Dockerfile, pytest.
- [x] `sam3`, `hunyuan3d`, `comfyui` manifest drafts: only help texts and parameters, validated
      with the model; values are marked (?) until their phases (entries).

**Done criteria**
- `uv run pytest` is green in `mshub-hub` (manifest tests) and `services/echo`.
- `docker build -t mshub-echo:dev services/echo` succeeds.
- With `docker run --rm -p 127.0.0.1:18000:8000 mshub-echo:dev`:
  - `/healthz` returns 503 first, then 200;
  - `curl -F params='{"msg":"hi"}' -F file=@x.txt …/api/infer` returns a zip containing
    `result.json` and `files/x.txt`.
- All four manifests validate.

**Outcome (2026-12-21):**
- Manifest model `mshub-hub/src/mshub_hub/manifest.py`:
  - field rules and cross-checks (written to 03 §1);
  - `load_manifest` (name = directory name), validator `python -m mshub_hub.manifest`.
  - `uv run pytest`: 38 tests green (hub, including the health test); `ruff` clean.
- `make schema` → [schemas/manifest.schema.json](schemas/manifest.schema.json) (19 fields, 6
  submodels). `make validate-manifests` → `comfyui`, `echo`, `hunyuan3d`, `sam3`, all four OK.
- `services/echo`: FastAPI worker + manifest + Dockerfile (non-root `worker` user).
  - `uv run pytest`: 11 tests green, including a 3 MB file upload.
  - Learned: the default `max_part_size` of Starlette's `request.form()` is 1 MB; echo raises it
    to 1 GB, and the rule was written to 03 §2.
- Docker verification (`mshub-echo:dev`, `MSHUB_ECHO_LOAD_DELAY=3s`):
  - `/healthz` 503 → 200 at ~4 s;
  - `/api/infer` → `application/zip` with `result.json` + `files/x.txt`;
  - `fail=true` → 500 `{"error": "requested failure (fail=true)"}`;
  - container `uid=999(worker)`.
- Cleanup: the container went away with `--rm`; the `mshub-echo:dev` image and `.tmp/` were deleted.
- The (?) values in the draft manifests (repo IDs, VRAM, Hunyuan parameters) are verified in
  their own phases.
- Phase 1 commit is `v0.0.2`; the user approved Phase 2 (2026-12-21).

---

## Phase 2 — Hub

**Goal:** the hub runs the whole lifecycle for any entry that follows the manifest; verified with
`echo`.

**Tasks**
- [x] Config module: every env variable in
      [03-contracts.md §7](03-contracts.md#7-environment-variables); fails immediately if one
      is missing (mshub-hub).
- [x] Catalog:
      - discovery of `/src/services/*/mshub.yaml`, reload on change (mtime);
      - weights presence check against `/hf/hub`;
      - image presence through the Docker API.
- [x] Builder: builds from `/src/services/<name>` as a job, the log streams into the job message;
      `--clean` deletes the entry's named volumes.
- [x] Lifecycle:
      - creation with labels, network, mounts (resolved from `MSHUB_MOUNT_*`), env, GPU request
        and, for apps, the published UI port;
      - waiting for health within `startup_timeout`;
      - stop/remove;
      - adopting labeled containers when the hub starts.
- [x] GPU arbiter: a ledger from the `vram_gb` of running entries; LRU eviction of `ready`
      models; `vram_busy` with the holders if that is not enough; `evict` and `wait` options.
- [x] Jobs:
      - FIFO queue per entry (one running job per entry);
      - forwarding to the worker, storing the zip in `/app/jobs`;
      - retention cleaner, cancellation.
- [x] Idle reaper; the `--keep` override is kept in hub memory and in a label.
- [x] The API endpoints in [03-contracts.md §4](03-contracts.md#4-hub-http-api-cli--hub).
- [x] Tests:
      - unit tests with a fake Docker layer;
      - integration tests with `echo` against real Docker (marked, run with
        `make test-integration`).

**Done criteria**
- `make up` → `curl 127.0.0.1:$MSHUB_HUB_PORT/healthz` 200.
- The integration test suite is green and covers these cases:
  - cold job (build → start → result) and warm job;
  - failing job (`fail=true` → job `error`, container stays `ready`);
  - idle stop after a short timeout;
  - eviction: two echo-like entries whose `vram_gb` exceeds the test budget;
  - `vram_busy` while busy;
  - after a hub restart, the running entry is adopted;
  - retention deletes old results.
- Round trip of a warm `echo` job through the hub < 1 s (measured, written in the Outcome).

**Outcome (2026-12-21):**
- Hub modules (`mshub-hub/src/mshub_hub/`): `config`, `catalog`, `docker_backend`,
  `supervisor` (lifecycle + GPU arbiter + reaper + adoption), `jobs`, `params`, `app`.
- **Deviation from the plan — build path:** the docker SDK's builder does not support BuildKit's
  `RUN --mount=type=cache` (used by all entry Dockerfiles, including echo). The docker CLI +
  buildx were copied into the hub image from `docker:29.5.2-cli`; builds use `docker build`,
  everything else uses the SDK. The version pin is in [06-environment.md](06-environment.md).
- **Contract clarifications (03 §4, §6, §2):**
  - `code` was added to the error object; the codes and their CLI exit code mapping were written
    to the table;
  - the `ps` response is `{"entries": […], vram_used_gb, vram_budget_gb}`;
  - entry images get no `REGISTRY` prefix (the hub builds locally); after a successful build the
    entry's old images are deleted;
  - the hub sends multipart to the worker even without files: with only form fields httpx2
    sends `x-www-form-urlencoded`, so `params` is a part without a file name.
- The weights check runs before the build (the order in 01 changed): an entry without weights is
  not built for nothing.
- `--keep`: written to the `io.mshub.idle_timeout` label when the container is created. A
  `--keep` given later to a running entry lives only in memory (labels cannot be changed);
  if the hub restarts, the value from creation time comes back.
- `MSHUB_SRC_HOST_DIR` is no longer given to the hub as env (compose uses it only for the `/src`
  mount); the build context is sent from the hub's `/src`.
- Tests:
  - `uv run pytest`: 75 unit tests green (fake Docker layer + httpx2 `MockTransport`
    workers); `ruff` clean.
  - `make test-integration`: 7 integration tests green (38.7 s). Cases covered:
    cold and warm job, failing job, idle stop (`--keep 2s`), LRU eviction with two 10 GB entries
    (budget 15 GB), `vram_busy` while busy and waiting with `--wait`, adopting the same container
    after a hub restart, retention cleanup.
- Live hub (`make build`):
  - `curl 127.0.0.1:7700/healthz` 200; the port is only on `127.0.0.1:7700`;
  - docker CLI 29.5.2 in the container = engine 29.5.2;
  - echo job from the host: cold 5.3 s (including the build); **warm round trip 61–74 ms**
    (10 jobs; submit + 10 ms polling + zip download). From inside the test container: 9–11 ms;
  - `docker restart mshub-hub` → echo is `ready` with the same container ID, the idle timeout
    came from the label;
  - sam3 job → `weights_missing`, hint `hf download facebook/sam3`;
  - when echo's idle timeout (2m) expired, the reaper stopped it.
- Leftovers: the `itest-*` containers and images were deleted at the end of the tests, and
  `mshub-hub:test` at the end of `make test-integration`.
- Phase 2 commit is `v0.0.3`; the user approved Phase 3 (2026-12-21).

---

## Phase 3 — CLI + walking skeleton

**Goal:** `mshub` works against the hub from any folder on the host; end to end with `echo`.

**Tasks**
- [x] `mshub-cli` package (`uv`, entry point `mshub`):
      the commands in [03-contracts.md §5](03-contracts.md#5-cli-surface-user--cli);
      dynamic flags from the manifest.
- [x] Output extraction rules (never overwrite), exit codes, `--json`.
- [x] `mshub docs` produces the catalog as one markdown help document.
- [x] Installation: `uv tool install --editable ./mshub-cli`; `MSHUB_URL` as a user env variable.
- [x] Tests: pytest against a fake hub (httpx2 `MockTransport`); argument building, errors,
      extraction rules.

**Done criteria**
- In a new PowerShell window, inside `%USERPROFILE%\Pictures`:
  - `mshub ls`, `mshub info echo` and `mshub run echo --help` work;
  - `mshub run echo --msg hi --file .\one.jpg` writes the result to that folder;
  - `mshub ps` shows `echo` with its remaining idle time;
  - once the timeout expires, `mshub ps` is empty.
- With the hub stopped, `mshub ls` exits with 3 and says how to start it.

**Outcome:** (2026-12-21) All done criteria were met.
- `mshub-cli` (httpx2 + rich, arguments with the stdlib `argparse`):
  - all commands in 03 §5;
  - `run` flags are built from the entry's manifest; `info`, `run <name> --help` and `docs`
    use the same markdown generator;
  - argparse's own texts were translated into Turkish (removed in Phase 9).
- 03 §5 was clarified and extended:
  - the no-overwrite rule: a subfolder if *any* path in the zip exists; short ID = the last 8
    characters of the job ID;
  - the CLI deletes the job from the hub after downloading the result;
  - Ctrl+C cancels a queued job; exit `130`;
  - `bool` → `--x/--no-x`; `floats` → separated by commas or spaces (PowerShell passes
    `10,20,30,40` as a single argument, both are accepted); `json` → `@file.json`;
  - `start` and `open` take `--keep/--evict/--wait` (the hub API already supported them);
  - the `--json` format: `{job, out, files}`;
  - `MSHUB_URL` has no default.
- For `mshub logs -f`, `GET …/logs?follow=true` was added to the hub (streams until the container
  stops); 03 §4 was updated. Hub tests: 76.
- `open` / `start`: if there is no image, the CLI first shows the build job with its progress; if
  weights are missing it skips the build (the hub refuses before building anyway).
- Tests: 31 CLI unit tests (fake hub: catalog, `run` multipart and type conversions, no
  overwriting, zip safety, error → exit code, Ctrl+C, open/build/ps/logs/docs);
  hub 76; `ruff` clean.
- Live verification (a new `powershell.exe`, `MSHUB_URL` read from the registry, current folder
  `%USERPROFILE%\Pictures`):
  - `mshub ls`, `mshub info echo`, `mshub run echo --help` exited with 0;
  - `mshub run echo --msg hi --file .\one.jpg` → `result.json` and `files\one.jpg`
    in that folder (3.1 s); the second run wrote under `echo-tq8dkxsc\`;
  - `mshub ps` → `echo ready 1m 59s`; after the idle timeout (2m) `no running entries`;
  - `mshub logs echo -f` showed the new job's log line live;
  - `docker stop mshub-hub` → `mshub ls` exited with 3, hint `make up`.
- Leftovers: the trial files in `Pictures` were deleted; the folder is back to how it was.
- Deliberate limit: in redirected output rich wraps tables at 80 columns; scripts have `--json`
  (only on `run`; added later for `ls`/`ps` if needed).
- Phase 3 commit is `v0.0.4`; the user approved Phase 4 (2026-12-21).

---

## Phase 4 — sam3 entry

**Goal:** image segmentation with a text or example-box prompt through `mshub run sam3`
([decisions/0009](decisions/0009-sam3-1-image-path.md)).

**Tasks**
- [x] Weights: the user's cache holds `facebook/sam3.1`; the repo ID and
      `sam3.1_multiplex.pt` were verified.
- [x] Library choice: the official `sam3` package (there is no Transformers integration); the
      image path, point prompts and the torch version were tried → decision 0009 (approved by
      the user).
- [x] `services/sam3` worker:
      - `uv` project: torch 2.10.0 from the cu128 index, `sam3` pinned to a commit; heavy
        dependencies only on Linux (so that unit tests run on the host);
      - the model loads in the background, `/healthz` is 503 meanwhile; checkpoint key
        compatibility is checked (only `convs.3` may be missing);
      - prompts `--prompt`, `--box`, `--exclude`, `--threshold`; EXIF orientation is applied;
      - outputs `result.json`, `masks/<i>.png`, `overlay.png`.
- [x] Manifest: `weights` → `facebook/sam3.1` (`allow_patterns`), parameters and examples
      according to decision 0009; `vram_gb` is measured.
- [x] Tests: unit tests with a fake segmenter (request validation, zip, masks,
      overlay); added to `make test`.
- [x] Live measurement: cold start, the time mshub adds to a warm call, VRAM after going idle
      (`nvidia-smi`).

**Done criteria**
- The sam3 success criteria in [00-purpose-and-scope.md](00-purpose-and-scope.md#success-criteria)
  are met, with measurements.

**Outcome:** (2026-12-21) All done criteria were met.
- Weights and path: `facebook/sam3.1` from the user's cache, with the image model of the official
  `sam3` package ([decisions/0009](decisions/0009-sam3-1-image-path.md)).
  - Tried and dropped: point prompts (3.1's tracker weights do not match), the official 3.1
    video predictor (broken in this commit), the shared torch 2.16 base (no `torch.jit.script`).
  - The user chose: no points; the prompts are `--prompt`, `--box`, `--exclude`, `--threshold`.
- `services/sam3`:
  - `uv` project; torch 2.10.0+cu128 and `sam3@8a0d491` only on Linux, only the contract layer
    on the host;
  - `setuptools<82` (sam3 uses `pkg_resources`; it was removed in 82);
  - two-stage Dockerfile (git only in the build); image 12.1 GB; build through the hub 7 min 56 s.
- Worker: the model loads in the background (`/healthz` 503). Checkpoint keys are checked:
  1166 tensors loaded, 36 unused, 4 allowed missing (`convs.3`).
  - bf16 autocast; EXIF orientation is applied;
  - instances in descending score order; `result.json` + `masks/<id>.png` + `overlay.png`
    (mask, box, `id score` label).
- Tests: 19 sam3 unit tests (fake segmenter); added to `make test`.
- Live measurement (a new `powershell.exe`, `%USERPROFILE%\Pictures`):
  - cold `mshub run sam3 --image … --prompt wheel` → 4 wheels (0.95–0.88): 52 s the first time,
    39 s the second (model load 34.6 s; 3.5 GB checkpoint from a Windows bind mount);
  - warm, 800x534: model 180–200 ms, total 760–800 ms → **mshub's overhead is
    560–620 ms** (~360 of it is CLI process startup);
  - 12 MP image: 1.9–2.4 s end to end;
  - VRAM: 3.8 GB loaded, peak ≈ 5.5 GB during inference (also at 12 MP) → `vram_gb: 6`;
  - after `--keep 1m` the reaper stopped it; VRAM went back to 1659 MiB (1660 at the start);
  - box example: the box of one bag → all 4 bags (0.96–0.86);
  - without a prompt, exit 2 and a Turkish message.
- Found and fixed while measuring:
  - hub: all images were listed to get the state of a single entry. On Docker Desktop
    `images.list` takes ~300 ms; `image_exists` (~20 ms) is used now.
    `GET /api/catalog/<name>` 310 → 40 ms. Hub 77 tests.
  - CLI: job polling starts at 20 ms and grows by a factor of 1.2 (instead of a fixed 250 ms).
  - CLI: `--help` redirected to `NUL` failed with a cp1252 error; the criterion is now the
    encoding of the stream, not `isatty`. CLI 33 tests.
- Leftovers: the trial files in `Pictures` were deleted.
- Phase 4 commit is `v0.0.5`; the user approved Phase 5 (2026-12-21).

---

## Phase 5 — comfyui entry

**Goal:** `mshub open comfyui` opens the user's existing ComfyUI with its models and custom
nodes ([decisions/0008](decisions/0008-comfyui-existing-folder.md)).

**Tasks**
- [x] The folder was examined (2026-12-21):
      - ComfyUI `9d1abc0`, Windows venv with torch 2.11.0+cu128 / Python 3.12;
      - 5 custom nodes; `segment-anything-2` and `controlnet_aux` use `torch.jit.script`
        and break on torch 2.16;
      - the workflow's node types come only from installed packages (core, KJNodes,
        controlnet_aux, segment-anything-2).
- [x] Runtime image:
      - `python:3.12` + torch 2.11.0/torchvision 0.26.0/torchaudio 2.11.0 cu130 (the user's
        version on Windows, CUDA 13 build; not the shared 2.16 base; written to 06);
      - system packages: git (Manager), ffmpeg (VideoHelperSuite), libgl1 +
        libglib2.0-0 (opencv).
- [x] Entrypoint (venv in the `mshub-comfyui-venv` volume):
      - `--system-site-packages`; torch comes from the image, pinned by a constraints file;
      - source: the mounted `requirements.txt` and every `custom_nodes/*/requirements.txt`;
      - installs with **pip**: uv does not count system site-packages as installed and would
        download torch again;
      - reinstalls only when the hash changes.
- [x] The image's own `extra_model_paths.yaml`: the mounted models folder (`/models`), with
      ComfyUI's standard folder names.
- [x] The workflows folder is mounted read-only (`MSHUB_MOUNT_COMFYUI_WORKFLOWS` →
      `user/default/workflows/ComfyUI-workflows`); requested by the user (2026-12-21).
- [x] Manifest: health probe, `ui.host_port: 8188`, `startup_timeout`, `vram_gb`.
- [x] Live measurement:
      - first start (including pip install) and later starts;
      - all node types of the workflow are in `/object_info`;
      - no change in the Windows folder beyond what ComfyUI itself writes
        (`git status`).

**Done criteria**
- The ComfyUI criterion in [00-purpose-and-scope.md](00-purpose-and-scope.md#success-criteria)
  is met.
- The user's `video_wan2_2_14B_animate.json` workflow loads without missing node types.

**Outcome:** (2026-12-21) All done criteria were met.
- `services/comfyui`: `Dockerfile`, `requirements-image.txt`, `entrypoint.py`,
  `extra_model_paths.yaml`, manifest, README. Image 8.76 GB; it contains no ComfyUI code.
- torch build: cu128 (the same as the Windows venv) was tried first, then replaced by cu130 for
  two reasons:
  - onnxruntime-gpu 1.32, installed by `controlnet_aux`, needs CUDA 13; on cu128
    `libcublasLt.so.13` was not found and DWPose silently fell back to the CPU. On cu130 the CUDA
    session opens (when torch is loaded first, it finds the libraries there);
  - on `sm_120` ComfyUI warned about "very bad performance" for CUDA < 13; the warning is gone.
- Live measurement (`mshub open comfyui --no-browser`):
  - first start, empty venv (after `mshub build comfyui --clean`): **172–176 s**
    (pip install of a ~4.7 GB venv);
  - later starts: **17–23 s**; `open` takes 0.4 s when it is already running;
  - reinstall after the requirements changed (cu128 → cu130): 21 s;
  - `/object_info` has 1502 node types; none of the 36 types in
    `video_wan2_2_14B_animate.json` is missing; the UI returns `200`; bf16 matmul works on the GPU;
  - Windows folder: `git status` clean; the only changes are what ComfyUI itself writes
    (`temp/`, `user/comfyui_8188.log`, `user/__manager/cache/`) and the empty mount point of the
    workflows mount, `user/default/workflows/ComfyUI-workflows/`;
  - VRAM: ~0.3 GB idle (CUDA context). The Wan 14B workflow was not run (it needs an input video
    and minutes of generation); `vram_gb: 14` comes from the size of the model.
- Found and solved: even without changes, `mshub build comfyui` sometimes rebuilt the pip layer
  (4–8 min; the apt layer came from the cache). The hub's code was not the cause: the same
  command sometimes came from the cache and sometimes did not, both in the hub and by hand. The
  cause was Docker Desktop's build cache limit (`builder.gc.defaultKeepStorage: 20GB`): with a
  reclaimable part of ~13.7 GB, each new 7.8 GB pip record pushed it above 20 GB, and GC deleted
  one pip record and went down to 19.76 GB. There is no direct log evidence, because the engine
  log does not record GC. With the user's approval the limit was raised to 150 GB (06); Docker
  Desktop restarted, the same containers came back; the build takes 5 s from the cache.
- The first build took 21 min, most of it apt downloads from a slow Debian mirror.
- Phase 5 commit is `v0.0.6`; the user approved Phase 6, scope: shape first, then a texture
  trial (2026-12-21).

---

## Phase 6 — hunyuan3d entry

**Goal:** `mshub run hunyuan3d --image obj.png` returns a GLB mesh.

**Tasks**
- [x] **User:** weights in the HF cache (2026-12-21): `tencent/Hunyuan3D-2.1` complete (30
      files, 14.9 GB; leftovers of a partial download were deleted). `tencent/Hunyuan3D-2` is
      also downloading.
- [x] Version choice: shape 2.1, texture 2.0, approved by the user
      ([decisions/0010](decisions/0010-hunyuan3d-shape-2-1-texture-2-0.md)).
- [x] Code: `hy3dshape` (2.1, `82920d6`) and `hy3dgen.texgen` (2.0, `f8db630`) pinned to
      commits; both work on torch 2.11.0+cu130 (06).
- [x] Shape:
      - worker: image → untextured GLB; background removal (`rembg`, its model is in the image),
        number of steps, octree resolution, seed;
      - result zip: `mesh.glb`, `result.json` (timings, triangle count), the input with its
        background removed;
      - unit tests with a fake model (like sam3): 26 tests (including the texture parameter).
- [x] Manifest: two weights items, the measured `vram_gb: 12` and timings; README.
- [x] Live measurement (shape, 2026-12-22): first start 100–117 s (`mshub run` total
      163–185 s), warm ~35 s, peak VRAM ~8.7 GB; the mesh is watertight and was opened and
      viewed in Blender 5.2. Found and solved:
      - `pymeshlab` could not find `libGL` etc. on the slim base → libraries added to the runtime
        stage;
      - transformers 5.x renamed the DINOv2 layers and the 2.1 checkpoint did not load
        → `transformers<5` (4.57.6);
      - gradio's `num_chunks=200000` raised the peak to 13.7 GB → 20000 (same time,
        same mesh, 8.7 GB);
      - the faint alpha (≤ 8) that rembg leaves in the background produced a floor plate → fully
        transparent after removal;
      - the empty-surface traceback of the 2-step warm-up ended up in the logs → swallowed during
        warm-up.
- [x] Texture (2026-12-22):
      - `custom_rasterizer` is built for `sm_120` (separate stage, `nvidia/cuda:13.0.2-devel`);
        the C++ module of `differentiable_renderer` is not built, upstream also uses the pure
        Python one;
      - `--texture`: 2.0 delight + paint after the shape. 2.0's VRAM saving mode (CPU
        offloading) did not work in this code; shape↔texture swapping instead (decision 0010
        updated);
      - VRAM and time were measured: it fits (peak ~11.2 GB), a warm textured request takes ~75 s.

**Done criteria**
- The shape GLB produced from a sample image opens in Blender.
- The texture step either works or is moved to the backlog with the reason written down.

**Outcome:** (2026-12-22) Both done criteria were met: the shape GLB opened in Blender 5.2, and
the texture step works.
- `services/hunyuan3d`: worker (`app.py`, `core.py`, `model.py`), four-stage Dockerfile
  (upstream code, rasterizer build, dependencies, runtime), manifest, README, 26 unit
  tests. Image 10.4 GB.
- Live measurement (octree 256, 50 steps):
  - first start 100–123 s; warm request without texture ~35 s; peak VRAM ~8.7 GB;
  - warm request with texture ~75 s (shape 34, triangle reduction ~3, swap ~8–11 + ~6, painting
    21–24 s); first texture request +40 s; peak VRAM ~11.2 GB;
  - textured mesh with 40 thousand triangles, 2048² texture; painted correctly from the front
    and the back in Blender (sign lettering, eyes, beak).
- Found and solved (in addition to those in the shape step):
  - diffusers 0.43 does not run `unet/modules.py` in the paint model's weights folder without
    `trust_remote_code` → the pipeline is built component by component from the pinned classes in
    the image; no code runs from the HF cache;
  - 2.0's CPU offloading is broken in two places: it loads the models onto the GPU first (load
    288 s, VRAM 15.7 GB) and the pipeline creates tensors directly on `cuda` → swapping;
  - during swapping the process held on to freed RAM (RSS 12.8 GB): once the page cache and swap
    space filled up, startup rose to 268 s and swapping to 37–48 s → `malloc_trim` (RSS ~8.6–10 GB;
    startup 123 s, swapping 8–11 s);
  - `expandable_segments` brought the reserved peak of painting down from 13.7 to 11.5 GB;
  - the hub's `hf download` hint did not repeat `--include` for several patterns (hf treats the
    second value as a file name) → fixed, test added.
- To the backlog: building a running entry in the hub leaves it on the old image; the shared base
  image idea.

---

## Phase 7 — Status display + agent skill

**Added (user request, 2026-12-22):** `mshub` should show in color whether a model is ready on
the GPU, can be loaded or cannot be loaded; other agents should find mshub through a skill.

**Goal:** typing `mshub` shows at a glance whether each entry can run right now; every Claude
session on this machine does model jobs with mshub.

**Tasks**
- [x] Hub: `availability` in the catalog response (`ready` · `startable` · `blocked` + reason);
      the VRAM verdict comes from the arbiter's eviction plan, without side effects
      ([decisions/0011](decisions/0011-hub-computes-availability.md)); 5 new unit tests (hub 83).
- [x] CLI: colored dot + reason in the `ls` table (the separate weights column is gone); bare
      `mshub` shows the status table, the VRAM line and a command hint; `info` / `docs` print the
      same label; CLI 35 tests.
- [x] Skill: `mshub-cli/skill/SKILL.md`; `make install-skill` copies it to
      `~/.claude/skills/mshub/`; open Claude sessions see it without a restart.
- [x] Docs: 00, 02 (availability), 03 §4–5, 06, CLAUDE.md, READMEs; the backlog became an
      unnumbered section (so that phase numbers do not shift).

**Done criteria**
- On the live hub all three colors are seen with the correct reason (a ready model, a stopped
  model, an entry without weights or VRAM).
- A new agent that reads only the skill does a requested job with mshub without being given a
  model name.

**Outcome:** (2026-12-22) Both done criteria were met.
- On the live hub the three colors were seen with the correct reason:
  - with nothing running, all four entries were `startable`;
  - with sam3 running, sam3 was `ready`, hunyuan3d and comfyui `startable — stops idle sam3`;
  - with comfyui running, sam3 and hunyuan3d were `blocked — no VRAM; --evict stops
    comfyui`. A plain `mshub start sam3` really did return `4` at that moment.
- Skill trial: an agent that could not see this session's context was given only the path of the
  skill and "extract the mask of the penguin in this image". It followed `mshub` →
  `mshub info sam3` → `mshub run sam3 … --json` on its own; exit `0`, cold ~29 s, 1 mask.
- The gaps the agent found were closed in the same phase:
  - `--json` paths were relative and separated by `\` → absolute, separated by `/`;
  - without a terminal no progress was printed at all → one line per state change;
  - the skill relied on color → on labels; extraction of `--out`, tags in model choice.
- Once the skill was copied to `~/.claude/skills/mshub/`, it appeared in the list of open Claude
  sessions without a restart.
- Tests: hub 83, CLI 36 (previously 78 / 33).

---

## Phase 8 — sam3d entry (SAM 3D Objects)

**Added (user request, 2026-12-22):** try Meta's SAM 3D Objects model (image + mask → 3D of the
object). The official installation wants 32 GB of VRAM and torch 2.5.1 cu121; this machine has
16 GB and `sm_120`. The phase finds out by measuring whether it fits.

**Goal:** `mshub run sam3d --image … --mask …` produces the 3D of an object (gaussian splat
`.ply`, and a `.glb` mesh if possible) on this machine.

**Tasks**
- [ ] **User:** access to `facebook/sam-3d-objects` (gated) and
      `hf download facebook/sam-3d-objects --include "checkpoints/*"` (~13 GB).
- [x] Code: `facebookresearch/sam-3d-objects` pinned to `f91db41`; torch 2.8.0 cu128, kaolin
      0.18.0, spconv-cu126; pytorch3d and gsplat are built from source; flash-attn and xformers
      were not needed (`sdpa`); the dinov2 code is in the image
      ([decisions/0012](decisions/0012-sam3d-objects.md)). The image was verified with the
      network off.
- [x] **Added (user request, 2026-12-22):** the repo can be installed on other machines.
      - Machine-specific paths and folder listings were removed from the docs; host paths are
        only in `.env`.
      - The CUDA extensions of `hunyuan3d` and `sam3d` are for RTX 20–50 instead of only `sm_120`.
      - `.gitattributes`: LF on every machine.
      - The ComfyUI paths are optional: if empty, only `comfyui` cannot start.
- [ ] VRAM: stages are moved onto the GPU one at a time, bf16 is tried; peak VRAM is measured
      within the 15 GB budget.
- [ ] `services/sam3d` worker: image + mask (or an image with an alpha channel) → zip
      (`.ply`, and `.glb` if possible); manifest, README, unit tests.
- [ ] Live measurement: cold/warm time, peak VRAM; an end-to-end trial with a sam3 mask.

**Done criteria**
- The output produced from a sample image and a sam3 mask opens in a viewer (splat, or mesh in
  Blender); peak VRAM and timings are in the Outcome.
- If it does not fit: the approaches tried and the measured peak VRAM are written in the Outcome,
  and the work goes back to the backlog with the reason.

---

## Phase 9 — English repo with a Turkish option

**Added (user request, 2026-12-22):** the repo became public; the default language should be
English, with Turkish offered as well. Done while Phase 8 waits for its weights.

**Goal:** someone who does not know Turkish can read and install the repo; a Turkish reader finds
the docs in their own language.

**Tasks**
- [x] Docs: English in `mshub-docs/`, Turkish in `mshub-docs/tr/`
      ([decision 0013](decisions/0013-english-by-default.md)).
- [x] READMEs: `README.md` in English, `README.tr.md` in Turkish; linked to each other.
- [x] Code comments, tests, CLI and hub messages, manifests, configuration comments, the
      skill and `CLAUDE.md` in English.

**Done criteria**
- No Turkish text is left in the repo apart from commit messages and the Turkish docs (by scan).
- Tests, `make validate-manifests` and the docs check are clean; links work in both languages.

**Outcome:** (2026-12-22) Both done criteria were met.
- The scan finds no Turkish outside the Turkish docs; all links and anchors in the two
  languages resolve.
- 196 unit tests pass (same count as before), 5 manifests are valid, the schema was regenerated.
- Only text changed in the code, except that the CLI's Turkish argparse table was removed.
- The integration tests were not run, and no image was rebuilt: a running hub keeps its Turkish
  messages until `make build`.

---

## Backlog

Work that has not entered a phase; it has no done criteria. An item is moved into a phase before
it is done.

- SAM 3 video segmentation / tracking.
- Point and single-object box prompts with `facebook/sam3` (not available in 3.1, decision 0009).
- New entry candidates (Z-Image-Turbo, Video-Depth-Anything,
  Gemma 4, LTX).
- An MCP server that exposes the hub, so that Claude can call entries as tools.
- A small web dashboard for the hub (catalog, ps, logs).
- A CI job per component (image release on the `hub/v*` tag).
- Measured VRAM instead of manifest estimates (`nvidia-smi` breakdown per container).
- The CLI starting the hub itself if it is not running.
- Measuring comfyui's `vram_gb: 14` by actually running the Wan 2.2 Animate workflow
  (not run in Phase 5; the user will not use it for now, 2026-12-21).
- Hub: `mshub build` while an entry is running builds the new image, but the running container
  continues on the old one (seen in Phase 6); the new code does not take effect unless the user
  runs `mshub stop`. Candidate solutions: restart it after the build if it is idle, or an "old
  image" warning in `ps`.
- Idea (2026-12-22, user: keep it as an idea for now): a shared base image for the GPU entries
  (Python + torch + CUDA once); each entry adds its own packages on top. The three GPU images are
  ~31 GB, mostly repeated torch. Prerequisite: sam3 moving from torch 2.10 cu128 to 2.11 cu130.
