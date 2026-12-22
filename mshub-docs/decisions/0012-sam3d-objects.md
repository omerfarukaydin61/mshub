# 0012 — The sam3d entry runs SAM 3D Objects on torch 2.8.0 cu128, moving models onto the GPU one at a time

Date: 2026-12-22 · Status: accepted

## Context

The user wanted to try Meta's SAM 3D Objects model (image + mask → 3D of the object)
(2026-12-22). It is not a mode of SAM 3.1 (the sam3 entry) but separate code and weights.

Official installation (`facebookresearch/sam-3d-objects`, `f91db41`, `doc/setup.md`):
- "A NVIDIA GPU with at least 32 Gb of VRAM", Linux only;
- a conda environment pinned to CUDA 12.1 and torch 2.5.1 cu121 (no `sm_120`); kaolin, spconv,
  xformers, pytorch3d, flash-attn, gsplat; most of the 88-line `requirements.txt` is for
  training and development (bpy, wandb, sagemaker…);
- the weights are `facebook/sam-3d-objects` (gated, ~13 GB); at run time MoGe
  (`Ruicheng/moge-vitl`) is loaded from Hugging Face and the DINOv2 code from GitHub through
  torch.hub.

Review of the code (Phase 8):
- The reason for 32 GB: the pipeline builds seven models and two condition encoders in fp32 on
  the GPU at the same time. The model calls are sequential (condition → sparse structure →
  structured latent → decoders).
- The attention layers use torch `sdpa` by default; flash-attn is selected only on A100/H100.
  xformers is not needed.
- The default call (`use_vertex_color=True`, postprocessing and texture baking off) does no
  rendering; gsplat and nvdiffrast are only imported or not used at all.
- The newest torch that supports `sm_120` and has a package on NVIDIA's kaolin wheel page:
  torch 2.8.0 cu128 (none for 2.9 and later).

## Decision

The user asked for the trial; finding the VRAM limit by measuring is the work of this phase.

- **Stack:** Python 3.12, torch 2.8.0 + torchvision 0.23.0 cu128, kaolin 0.18.0,
  spconv-cu126 2.3.8, MoGe `a8c3734`. pytorch3d (`75ebeea`) and gsplat (`2323de5`) are built as
  wheels in a CUDA 12.8 devel stage (RTX 20–50 architectures).
- **Code:** `sam3d_objects` is put into the image from a pinned commit (not installed as a
  package). The dinov2 code is put into the torch.hub cache at a pinned commit; the container
  does not go to GitHub.
- **VRAM:** models are built on the CPU; each model is moved to the GPU right before its
  `forward`, and the one on the GPU at that moment moves to the CPU. Peak VRAM is bounded by the
  largest single model. MoGe stays on the GPU.
- **Interface:** image + mask (white = object), or an image with a transparent background. The
  output is a GLB with vertex colors, a gaussian splat PLY and the object's placement (pose). The
  sam3 entry is used for the mask; sam3d does no segmentation of its own.

Not chosen:
- The official stack (torch 2.5.1 cu121): does not work on this card.
- Converting the weights to bf16 and keeping them all on the GPU: a step that changes output
  quality before moving models one at a time has been measured; reconsidered with measurements
  if needed.
- Texture baking (`with_texture_baking`) and scene layout refinement: they need the rendering path
  (nvdiffrast/gsplat); not in the first version, to the backlog.

## Consequences

- One model on the GPU at a time on a 16 GB card: peak VRAM and request time are in the Phase 8
  Outcome.
- Models move CPU ↔ GPU on every request; the share this adds to the time is measured.
- Container RAM: waiting models are on the CPU (~13 GB in fp32); the Docker VM has 25 GB.
