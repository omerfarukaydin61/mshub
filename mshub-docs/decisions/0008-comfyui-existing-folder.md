# 0008 — ComfyUI runs by mounting the existing folder on the host; the image only provides the runtime

Date: 2026-12-21 · Status: accepted

## Context

The user already has a ComfyUI folder (git clone + 5 custom nodes + user data) and a separate
models folder. They use them with a Windows `.venv`. Options:

| Option | Cost |
|---|---|
| The image clones its own ComfyUI | a second ComfyUI with different nodes and settings; the user's work is not there |
| Copy the folder into the build context | a copy of many GB, goes stale, the build context is outside the entry directory |
| **Mount the folder; image = CUDA/PyTorch runtime** | the Python dependencies of ComfyUI and the custom nodes must be installed at startup, not in the build |

## Decision

- The `mshub-comfyui` image (`services/comfyui`):
  - `python:3.12` + torch 2.11.0 / torchvision 0.26.0 / torchaudio 2.11.0, CUDA 13.0 build
    (cu130). The version is the one that works in the user's Windows venv. The CUDA 13 build was
    chosen for two reasons: onnxruntime-gpu 1.32, installed by `controlnet_aux`, needs the CUDA 13
    libraries (on cu128 DWPose silently fell back to the CPU); and on `sm_120` ComfyUI warns about
    slowness for CUDA < 13. It is not the shared 2.16 base: `segment-anything-2` and
    `controlnet_aux` use `torch.jit.script`, which was removed in 2.16;
  - the system libraries ComfyUI nodes often need (git, ffmpeg, libgl1,
    libglib2.0-0);
  - it contains no ComfyUI code.
- The ComfyUI folder is mounted read-write (`MSHUB_MOUNT_COMFYUI_SRC`). This lets
  ComfyUI-Manager install nodes, and outputs land where they do today. The models folder is
  mounted read-only (`MSHUB_MOUNT_COMFYUI_MODELS`). The workflows folder is also mounted
  read-only (`MSHUB_MOUNT_COMFYUI_WORKFLOWS`): it appears in the UI's workflow list as
  `user/default/workflows/ComfyUI-workflows`; new workflows are still saved to
  `user/default/workflows`.
- The entrypoint keeps a venv in a volume named `mshub-comfyui-venv`:
  - with `--system-site-packages`; torch comes from the image and a constraints file pins it;
  - it installs the `requirements.txt` of ComfyUI and of every enabled custom node only when the
    content hash changes;
  - installation is done with **pip**: uv does not count system site-packages as installed and
    would download torch again into the venv.
- The image's own `extra_model_paths.yaml` (passed with `--extra-model-paths-config`)
  points to the mounted models. The Windows file in the folder is not touched.
- The `.venv` in the folder is ignored. `PYTHONDONTWRITEBYTECODE=1` prevents caches from being
  written into the user's folder.

## Consequences

- The same ComfyUI, nodes and workflows inside and outside Docker.
- The first start after a node change is slow (pip install); later ones are fast.
- A custom node whose dependencies conflict with the image's torch can break the venv.
  `mshub build comfyui --clean` deletes the volume and reinstalls.
- Bind-mounted Windows folders are slower than native Linux storage (?); measured in
  Phase 5.
