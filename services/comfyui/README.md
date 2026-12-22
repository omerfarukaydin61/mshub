# services/comfyui

English · [Türkçe](README.tr.md)

Runtime environment for ComfyUI. It mounts the existing ComfyUI folder on the host (code, custom
nodes, workflows, outputs) and the models folder into the container, and serves the interface on
`127.0.0.1:8188`. Choice and rationale:
[../../mshub-docs/decisions/0008-comfyui-existing-folder.md](../../mshub-docs/decisions/0008-comfyui-existing-folder.md).

Kind: **app entry**. It is not a compose service: the hub builds, starts and stops it according
to `mshub.yaml`. The image and container name is `mshub-comfyui`
([../../mshub-docs/decisions/0003-manifest-based-entries.md](../../mshub-docs/decisions/0003-manifest-based-entries.md)).

## Running

```bash
mshub info comfyui
mshub open comfyui              # starts the container; when ready, opens 127.0.0.1:8188 in the browser
mshub stop comfyui              # apps do not stop on their own when idle
mshub build comfyui --clean     # if the dependencies break: deletes the venv volume and reinstalls
```

## Structure

| File | Role |
|---|---|
| `Dockerfile` | `python:3.12-slim-trixie` + git, ffmpeg, libgl1, libglib2.0-0; the torch trio; writes the torch versions to `/etc/mshub/constraints.txt` |
| `requirements-image.txt` | torch 2.11.0, torchvision 0.26.0, torchaudio 2.11.0 — PyTorch's cu130 index |
| `entrypoint.py` | creates `/venv` (a venv that sees the system packages), installs the dependencies, starts ComfyUI |
| `extra_model_paths.yaml` | points ComfyUI's standard model folders to `/models` |
| `mshub.yaml` | manifest: mounts, port, VRAM, interface |

At startup `entrypoint.py`:
1. computes a fingerprint from `ComfyUI/requirements.txt` and the `requirements.txt` of every
   enabled custom node (directories whose name does not start with `.` or `__`);
2. skips the installation if the fingerprint equals the stamp in `/venv`; otherwise installs with
   `pip install -c constraints.txt -r …`. The constraints keep the torch trio at the versions in
   the image;
3. runs `main.py --listen 0.0.0.0 --port $MSHUB_WORKER_PORT --extra-model-paths-config …`.

Installation uses `pip`, not `uv`: in a `--system-site-packages` venv, `uv pip` does not count the
system torch as installed and downloads it again.

The container runs as root: what ComfyUI itself writes to the mounted Windows folder (outputs,
nodes installed by Manager) needs no ownership mapping, because the Docker Desktop mount already
writes on behalf of the user.

## Mounts

Three host paths come from `.env`, and this entry needs all three; if one is empty, `mshub ls`
shows comfyui as `blocked` and the rest of the platform keeps working.

| Source | Target | Mode | Note |
|---|---|---|---|
| `comfyui_src` (`MSHUB_MOUNT_COMFYUI_SRC` in `.env`) | `/opt/ComfyUI` | rw | ComfyUI writes only its own files: `output/`, `input/`, `user/`, `custom_nodes/` |
| `comfyui_models` (`MSHUB_MOUNT_COMFYUI_MODELS`) | `/models` | ro | |
| `comfyui_workflows` (`MSHUB_MOUNT_COMFYUI_WORKFLOWS`) | `/opt/ComfyUI/user/default/workflows/ComfyUI-workflows` | ro | appears as `ComfyUI-workflows/` in the interface's workflow list. Docker creates an empty `ComfyUI-workflows` folder under `user/default/workflows` on Windows as the mount point |
| volume `mshub-comfyui-venv` | `/venv` | rw | Linux dependencies and the pip cache; `--clean` deletes it |

The `.venv` in the Windows folder is not used in the container. The Windows
`extra_model_paths.yaml` in the ComfyUI folder (`C:/…` base_path) resolves to a path that does not
exist on Linux and is harmless; the actual redirection comes from the file in the image.

## Environment variables

The hub provides them from the manifest when it creates the container.

| Variable | Example | Description |
|---|---|---|
| `MSHUB_WORKER_PORT` | `8188` | port ComfyUI listens on (manifest `port`) |
| `PYTHONDONTWRITEBYTECODE` | `1` | no `__pycache__` is written to the mounted folder |

## Endpoints

- `GET /` — the ComfyUI interface; the hub's readiness probe also uses it
  ([03-contracts.md §3](../../mshub-docs/03-contracts.md)).
