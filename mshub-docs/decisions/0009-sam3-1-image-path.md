# 0009 — The sam3 entry runs the SAM 3.1 weights through the image path of the official `sam3` package; no point prompts

Date: 2026-12-21 · Status: accepted

## Context

The user's HF cache does not hold `facebook/sam3` but **`facebook/sam3.1`**
(`sam3.1_multiplex.pt`, 3.5 GB). Model card: "checkpoint only; no Transformers integration",
code in `facebookresearch/sam3`. The SAM 3.1 announcement covers only video tracking (Object
Multiplex); no official 3.1 path for a single image is documented. At the start of Phase 4
(`sam3` commit `8a0d491`, torch 2.10.0+cu128, RTX 5070 Ti) the following was tried:

| Path | Result |
|---|---|
| `build_sam3_image_model` + 3.1 checkpoint | only `backbone.vision_backbone.convs.3.*` is missing: the 0.5× level that the image backbone discards anyway (`scalp=1`). Text prompt: truck 1 (0.87), wheel 4, window 6; bag 4 (0.89). Masks follow the edges. Warm: image + 3 prompts 0.2 s; peak VRAM 5.0 GB; load 28 s |
| Box prompt on the same path | a box is an **exemplar**: "all objects that look like this"; it can be positive or negative. Truck box → 1 instance (0.99) |
| Point / single-object box (the SAM 1 task, `enable_inst_interactivity`) | needs tracker weights; 3.1's tracker has the multiplex layout, and **all** 309 expected keys are missing. The output is random with untrained weights (score ≈ 0.5) |
| Official 3.1 video predictor, with the image as a single-frame video | internally broken in this commit: `init_state()` receives an unexpected `offload_state_to_cpu`; load 42 s |
| `pytorch/pytorch:2.16.0-cuda13.2` base (the shared base in 06) | `sam3` uses `torch.jit.script`, which was removed in torch 2.16; import error |

Options (the user was asked): use 3.1 without points; also download `facebook/sam3` and switch
to the official image path (including points); load both.

## Decision

- The user's choice: **SAM 3.1, without points.**
- Weights: `facebook/sam3.1`, only `sam3.1_multiplex.pt`.
- Inference: the official `sam3` package, pinned to a commit (uv git source):
  - `build_sam3_image_model(checkpoint_path=…, load_from_HF=False)`;
  - `Sam3Processor`;
  - bf16 autocast, as in Meta's examples.
- Prompts:
  - `--prompt`: a text concept;
  - `--box`: positive example boxes;
  - `--exclude`: negative example boxes.

  Any one of them is enough. `--points` was removed.
- Base: `uv` + **torch 2.10.0** from PyTorch's cu128 index (the version in Meta's
  README; the cu128 wheels include `sm_120`). The shared `2.16.0-cuda13.2` base is not used for
  this entry (the "an entry pins its own in its phase, with the reason" rule in 06).

## Consequences

- The user downloads nothing new. The hub's hint:
  `hf download facebook/sam3.1 --include "sam3.1_multiplex.pt"`.
- There is no "single object" segmentation: a box finds all instances that look like what is in
  the box. If a single object is needed, either the box is drawn tightly and `--threshold` is
  raised, or a point/box entry with `facebook/sam3` is added later (04, backlog).
- Loading the 3.1 checkpoint into the image model is not a use documented by Meta.
  If the `sam3` commit changes, key compatibility is checked again: the worker fails at startup
  if missing keys go beyond `convs.3`.
- The torch 2.10 / `sam3` pair is locked separately from the other entries; an update of the
  shared base does not affect this entry.
