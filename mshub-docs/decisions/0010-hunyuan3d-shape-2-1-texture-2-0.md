# 0010 — The hunyuan3d entry produces shape with Hunyuan3D-2.1 and texture with Hunyuan3D-2.0

Date: 2026-12-21 · Status: accepted

## Context

The plan assumed Hunyuan3D-2. The user first downloaded `tencent/Hunyuan3D-2.1` (30 files,
14.9 GB), then started downloading `tencent/Hunyuan3D-2`. The card is an RTX 5070 Ti, 16 GB.

According to the official docs (Context7, 2026-12-21):

| | Shape (image → untextured mesh) | Texture | Installation |
|---|---|---|---|
| **2.1** (`Tencent-Hunyuan/Hunyuan3D-2.1`, `82920d6`) | 10 GB VRAM | 21 GB VRAM; 29 GB for both together | Tested on Python 3.10 + torch 2.5.1 cu124. `requirements.txt` is pinned to old versions; the texture side needs `bpy==4.0` (wheel only for Python 3.10), `cupy-cuda12x`, `deepspeed` and manually downloaded RealESRGAN weights |
| **2.0** (`Tencent-Hunyuan/Hunyuan3D-2`, `f8db630`) | 6 GB; `turbo`/`fast` submodels | "16 GB in total for shape + texture", with `--low_vram_mode` (CPU offloading) | `hy3dgen` pip package, no pins |

The texture step of both versions needs CUDA extensions that must be built for `sm_120`
(`custom_rasterizer`, `differentiable_renderer`). torch 2.5.1 cu124 does not support `sm_120`.

2.0's texture step takes a mesh and an image; it does not care which shape model produced the
mesh.

## Decision

Approved by the user (2026-12-21).

- **Shape: Hunyuan3D-2.1.**
  - Weights: `tencent/Hunyuan3D-2.1` → `hunyuan3d-dit-v2-1/` (the VAE is inside this checkpoint).
  - Code: `hy3dshape` (`Hunyuan3D-2.1`, pinned to a commit). The image encoder (DINOv2) is inside
    the shape checkpoint; no separate download.
- **Texture: Hunyuan3D-2.0.**
  - Weights: `tencent/Hunyuan3D-2` → `hunyuan3d-delight-v2-0/`, `hunyuan3d-paint-v2-0/`.
  - Code: `hy3dgen.texgen` (`Hunyuan3D-2`, pinned to a commit). Only `custom_rasterizer`
    is built; upstream does not use the C++ module of `differentiable_renderer` either (the
    relative import finds the pure Python `mesh_processor.py` next to it).
  - The paint pipeline is not built with `from_pretrained(custom_pipeline=…)` but component by
    component from the pinned classes in the image: diffusers 0.43 does not run
    `unet/modules.py` in the weights folder without `trust_remote_code`; this way no code ever
    runs from the HF cache.
- One image, one worker. Texture is an optional parameter; shape and texture run one after the
  other and are not in VRAM at the same time.
- The background removal model (`rembg`) is put into the image at build time: the container does
  not go to the internet while running (the same principle as `HF_HUB_OFFLINE=1`).
- torch: the version that supports `sm_120` and runs both code bases is found by trial in Phase 6
  and written to 06. The candidate is comfyui's 2.11.0+cu130 (2.16 has no `torch.jit.script`).

Not chosen:

- 2.1 texture: the official 21 GB requirement does not fit on the card; `bpy==4.0` ties Python
  to 3.10.
- 2.0 shape: 2.1's shape fits on the card and is newer; 2.0 shape is considered in the backlog
  only if speed is needed (turbo).

## Consequences

- The manifest has two weights items. The user needs only two subfolders from 2.0 (~13.5 GB):
  `hf download tencent/Hunyuan3D-2 --include "hunyuan3d-paint-v2-0/*" --include "hunyuan3d-delight-v2-0/*"`.
- Two separate upstream code bases live in one image; both are pinned to a commit, and both are
  tried together on an update.
- With swapping, the texture step fits in 16 GB (measured in Phase 6): the texture models are
  loaded into RAM on the first texture request; during a request the shape model moves to RAM and
  the texture models to the GPU, and the reverse after painting.
  2.0's `--low_vram_mode` (diffusers CPU offloading) does not work in this code: the pipeline
  creates tensors directly on `cuda`, and loading also goes to the GPU first. The cost of swapping
  is ~30 s of transfer per request.
- License: 2.1's model card states the `tencent-hunyuan-community` license and a ban on use in the
  EU (`extra_gated_eu_disallowed`); 2.0's terms are in its own `LICENSE`. Compliance is the user's
  responsibility; mshub only reads the weights from the user's cache.
