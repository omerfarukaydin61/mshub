# Purpose and scope

## Purpose

A local hub that makes every ML model and ML service on this machine usable **from any folder
with a single CLI command**. There is no need to remember how each model is installed, which
Python environment it wants or how much GPU it takes. Each model or service runs in its own
Docker container. The hub starts that container when a request arrives, keeps it warm for a
while and stops it when it goes idle, so the single GPU is free for the next job.

## What the system does

1. **Catalog and help.** `mshub` (or `mshub ls`) lists every available model and service with a
   one-line description and a colored status: green `ready` (running), orange `startable` (cold
   start), red `blocked` (no weights, VRAM or mount), plus the reason. `mshub info <name>`
   prints the full help: what it does, the type and default of every parameter, outputs,
   examples, VRAM needs and where the weights come from.
2. **One-off inference on a model.** From any folder,
   `mshub run sam3 --image street.jpg --prompt "car"`:
   - if the `sam3` container is not running, the hub starts it (the model is loaded onto the GPU);
   - it runs the job;
   - the CLI writes the outputs to the current folder (or to `--out`).

   The container stays warm for the model's idle timeout; the next `run` starts without
   waiting.
3. **Interactive services with a web UI.** `mshub open comfyui`: the hub builds the image if
   needed and starts the container, and the CLI opens the web UI in the browser.
4. **GPU sharing.** The hub knows how much VRAM each entry needs. If a new one does not fit, it
   first stops idle models (least recently used first). It never silently shuts down a busy
   model or an open app.
5. **Lifecycle commands.** `mshub ps`, `mshub stop <name>`, `mshub logs <name>`,
   `mshub build <name>`; `--keep 30m` keeps a model warm for longer.

## Scope (first version)

- The hub service (`mshub-hub`), the CLI (`mshub-cli`) and the CPU test entry (`services/echo`).
- Model entries: **sam3** (SAM 3.1; image segmentation with a text or example-box prompt,
  [decisions/0009](decisions/0009-sam3-1-image-path.md)) and
  **hunyuan3d** (image → 3D mesh: shape with Hunyuan3D-2.1, optional texture with
  Hunyuan3D-2.0; [decisions/0010](decisions/0010-hunyuan3d-shape-2-1-texture-2-0.md)).
- App entry: **comfyui**, from the existing ComfyUI folder on the host.
- A single machine: Windows 11, Docker Desktop (WSL2), one NVIDIA GPU
  ([06-environment.md](06-environment.md)).

## Out of scope

- **Downloading weights.** The user downloads the weights into the Hugging Face cache
  (`hf download …`). The hub only checks that they are present; if they are missing, it gives
  the exact download command ([decisions/0005](decisions/0005-weights-in-user-hf-cache.md)).
- Access from other machines, authentication, multiple users. The hub listens only on
  `127.0.0.1`.
- Multiple GPUs, remote GPU servers, Kubernetes.
- Training and fine-tuning; only inference and interactive services.
- A web dashboard for the hub (deferred; the interface is the CLI).
- Running entries outside Docker (e.g. ComfyUI's Windows `.venv`).

## Success criteria

- From any folder (e.g. `C:\Users\…\Pictures`),
  `mshub run sam3 --image x.jpg --prompt "<concept>"` writes the masks, the overlay image and
  the JSON to that folder.
  - Cold start (container down, weights in the cache): finishes within **2 min** on an
    RTX 5070 Ti (measured in Phase 4: 39–52 s).
  - Warm call (container up): the overhead mshub adds to the model's own inference time is
    **< 1 s**.
- When the idle timeout expires, the model container is removed and its VRAM is freed
  (`nvidia-smi`).
- `mshub open comfyui` shows the ComfyUI UI with the user's models and custom nodes: within
  **3 min** after the first build, and in **< 60 s** on later starts
  (measured in Phase 5: first 172–176 s, later 17–23 s).
- If `sam3` is run while `hunyuan3d` is idle and the two do not fit together:
  - `hunyuan3d` is stopped automatically and `sam3` runs;
  - if an app is holding the VRAM, the CLI does not shut it down; it reports the situation and
    asks for `--evict`.
- `mshub ls` / `mshub info <name>` answer in **< 1 s** without starting any container and show
  every parameter a model accepts.
- Adding a new model takes only this: a new `services/<name>/` directory with a Dockerfile, a
  worker that follows the worker contract, and an `mshub.yaml`. **No change** in hub or CLI
  code.
