# Environment

What mshub requires from the host it runs on. Host-specific absolute paths are not written in
the repo; they are only in the gitignored `.env`.

## Requirements

| Item | Required | Tried with |
|---|---|---|
| Operating system | Windows 11 | Windows 11 Pro |
| Container runtime | Docker Desktop (WSL2 backend, Linux containers), `nvidia` runtime | engine 29.5.2 |
| GPU | one NVIDIA card; budget `MSHUB_VRAM_BUDGET_GB` (~1 GB less than the card's memory) | RTX 5070 Ti, 16 GB, driver 610.88 |
| RAM of the Docker VM | GPU entries keep models in RAM | 24 GB |
| Host tools | git, GNU make (with Git Bash), `uv`, `hf` | `uv` 0.13.1 |
| Disk | 9–17 GB per GPU image + weights | — |

**GPU generation:** RTX 50 (Blackwell, `sm_120`) needs a PyTorch built for CUDA ≥ 12.8; older
images run on the CPU or fail with "no kernel image". The entries in this repo use those builds.
The CUDA extensions we build ourselves (`hunyuan3d`, `sam3d`) are built for RTX 20, 30, 40 and 50
(`TORCH_CUDA_ARCH_LIST`); live trials were done only on an RTX 5070 Ti.

**Driver:** the CUDA version shown by `nvidia-smi` must not be lower than the CUDA of the images.
The entries use CUDA 12.8 and 13.0. The ceiling of the driver tried (610.88) is 13.3.

**Pinned GPU base image:** `pytorch/pytorch:2.16.0-cuda13.2-cudnn9-runtime` (3.5 GB).
Verified (2026-12-21, Spike A): `torch 2.16.0+cu132`, device `(12, 0)`, `sm_120` in the arch
list, matmul ran on the GPU. If an entry needs another base (e.g. a CUDA extension needs an
older torch), it pins one in its own phase, with the reason. Entries that do so:

| Entry | Torch | Reason |
|---|---|---|
| `sam3` | 2.10.0+cu128 (uv, PyTorch cu128 index; `python:3.12` uv image) | `sam3` uses `torch.jit.script`, which was removed in torch 2.16; this is the version Meta tested ([decisions/0009](decisions/0009-sam3-1-image-path.md)) |
| `hunyuan3d` | 2.11.0+cu130 (uv, PyTorch cu130 index; `python:3.12` uv image) | upstream's 2.5.1+cu124 does not work on `sm_120`; shape (2.1) and texture (2.0) were verified live on 2.11, Phase 6. The texture's `custom_rasterizer` is built in an `nvidia/cuda:13.0.2-devel-ubuntu24.04` stage (nvcc has the same major version as torch's CUDA). transformers < 5: 5.x changed the DINOv2 layer names and the 2.1 checkpoint does not load ([decisions/0010](decisions/0010-hunyuan3d-shape-2-1-texture-2-0.md)) |
| `sam3d` | 2.8.0+cu128 (uv, PyTorch cu128 index; `python:3.12` uv image) | the newest torch with a prebuilt kaolin package; pytorch3d and gsplat are built in an `nvidia/cuda:12.8.1-devel-ubuntu24.04` stage ([decisions/0012](decisions/0012-sam3d-objects.md)) |
| `comfyui` | 2.11.0+cu130 (pip, `python:3.12-slim-trixie`) | the version tried with common custom nodes; `segment-anything-2` and `controlnet_aux` use `torch.jit.script`; onnxruntime-gpu 1.32 needs CUDA 13 ([decisions/0008](decisions/0008-comfyui-existing-folder.md)) |

**The docker CLI in the hub image:** `docker` + `docker-buildx` (buildx v0.34.1), copied from
`docker:29.5.2-cli`. The version is kept equal to the Docker Desktop engine; when Docker Desktop
is updated, the tag in `mshub-hub/Dockerfile` is updated too.

**Build cache limit (recommended):** `~/.docker/daemon.json` →
`builder.gc.defaultKeepStorage: 150GB` (the Docker Desktop default is 20GB). With the default
limit, GC deleted comfyui's 7.8 GB pip layer and an unchanged image was rebuilt for 4–8 min
(Phase 5). To verify: `docker buildx inspect default` → `Reserved Space: 150GiB`. The setting is
in Docker Desktop → Settings → Docker Engine; the engine restarts when it changes.

**The `mshub` command on the host:** `uv tool install --editable ./mshub-cli` →
`~/.local/bin/mshub.exe` (Python 3.12 managed by uv). It is an editable
install: a change in `mshub-cli/src` takes effect without reinstalling; when a dependency
changes, the command is run again. `MSHUB_URL=http://127.0.0.1:7700` is a Windows user env
variable (`setx`); newly opened terminals see it.

**Agent skill:** `make install-skill` copies `mshub-cli/skill/SKILL.md` to
`~/.claude/skills/mshub/SKILL.md`; Claude sessions on this machine find mshub there for model
jobs (visible without a restart). The source is in the repo; when the skill changes, the command
is run again. When a new kind of capability is added (e.g. video, audio), it also goes into the
list of examples in the skill description.

## Host paths

All of them are in `.env`, in the form `C:/Users/…`:

| Purpose | Env variable |
|---|---|
| Repo (umbrella) | `MSHUB_SRC_HOST_DIR` |
| Job results (`./volumes/jobs`, gitignored) | `MSHUB_JOBS_HOST_DIR` |
| HF hub cache | `MSHUB_MOUNT_HF_CACHE` |
| ComfyUI folder (code, custom nodes, user data, input, output); optional | `MSHUB_MOUNT_COMFYUI_SRC` |
| ComfyUI models; optional | `MSHUB_MOUNT_COMFYUI_MODELS` |
| ComfyUI workflows; optional | `MSHUB_MOUNT_COMFYUI_WORKFLOWS` |

The default cache of `hf download` is `~/.cache/huggingface/hub`; if `HF_HOME` or
`HF_HUB_CACHE` is set on the host, `MSHUB_MOUNT_HF_CACHE` must point to that folder. Only this
`hub/` folder is mounted (read-only). The HF home, which has the `token` file next to it, is
never mounted. Entries run with `HF_HUB_OFFLINE=1`. `mshub info <name>` says which weights are
needed and gives the download commands.

**Bind source given to the Docker API:** Docker Desktop accepts all three forms (2026-12-21,
Spike B; docker SDK `Mount(type="bind")` + GPU device request from inside a container):
`C:/Users/…` · `C:\Users\…` · `/run/desktop/mnt/host/c/Users/…`. mshub uses the
`C:/Users/…` form in `.env`.

## ComfyUI folder

- If ComfyUI will not be used, the three `MSHUB_MOUNT_COMFYUI_*` are left empty: `comfyui` shows
  as `blocked` and the other entries work. If it will be used, all three are filled in.
- `MSHUB_MOUNT_COMFYUI_SRC` is a git clone of `comfyanonymous/ComfyUI`. If it contains a
  Windows `.venv`, mshub does not use it.
- `extra_model_paths.yaml` in the folder is not touched; the container uses its own
  configuration file.
- Running the Windows ComfyUI and mshub's at the same time conflicts on port 8188.

## Ports

| Port (127.0.0.1) | Use |
|---|---|
| `MSHUB_HUB_PORT` (7700) | hub API |
| 8188 | comfyui UI |
