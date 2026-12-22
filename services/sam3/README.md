# services/sam3

English · [Türkçe](README.tr.md)

SAM 3.1: segments every instance of a concept in an image from a text or example box prompt;
returns masks, an overlay and JSON. Choice of weights and prompts:
[../../mshub-docs/decisions/0009-sam3-1-image-path.md](../../mshub-docs/decisions/0009-sam3-1-image-path.md).

Kind: **model entry**. It is not a compose service: the hub builds, starts and stops it according
to `mshub.yaml`. The image and container name is `mshub-sam3`
([../../mshub-docs/decisions/0003-manifest-based-entries.md](../../mshub-docs/decisions/0003-manifest-based-entries.md)).

## Running

```bash
hf download facebook/sam3.1 --include "sam3.1_multiplex.pt"   # once, after accepting the license
mshub info sam3
mshub run sam3 --image photo.jpg --prompt "car"
mshub run sam3 --image shelf.jpg --box 120,80,260,300          # everything that looks like what is in the box
```

Development (on the host only the contract layer is installed; torch and sam3 are Linux-only
dependencies):

```bash
uv sync && uv run pytest        # unit tests with a fake segmenter
mshub build sam3                # image: built by the hub (torch 2.10.0+cu128, takes minutes)
```

## Structure

| Module | Role |
|---|---|
| `src/mshub_sam3/app.py` | worker contract: `/healthz`, `/api/infer`; the model loads in the background |
| `src/mshub_sam3/core.py` | prompt validation, EXIF orientation, mask PNGs, overlay, result zip (torch-free) |
| `src/mshub_sam3/model.py` | finds the checkpoint in the HF cache, checks that the keys match, `Sam3Processor`, bf16 |

Versions are pinned in `pyproject.toml` + `uv.lock`:
- torch 2.10.0 and torchvision 0.25.0, from PyTorch's cu128 index;
- `sam3`, `facebookresearch/sam3` commit `8a0d491`;
- setuptools < 82, because `sam3` uses `pkg_resources`.

The shared `pytorch:2.16.0-cuda13.2` base is not used: `sam3` uses `torch.jit.script`, which was
removed in torch 2.16.

## Environment variables

The hub provides them from the manifest when it creates the container.

| Variable | Example | Description |
|---|---|---|
| `MSHUB_WORKER_PORT` | `8000` | listening port |
| `HF_HUB_CACHE` | `/hf/hub` | HF hub cache, mounted read-only |
| `HF_HUB_OFFLINE` | `1` | weight downloads disabled |
| `MSHUB_SAM3_REPO` | `facebook/sam3.1` | HF repo of the checkpoint |
| `MSHUB_SAM3_CHECKPOINT` | `sam3.1_multiplex.pt` | checkpoint file in the repo |

## Endpoints

- `GET /healthz` — 200 once the model is loaded, 503 before that. If loading fails, the process
  exits; the reason stays in the logs.
- `POST /api/infer` — multipart `params` + `image` → zip
  ([03-contracts.md §2](../../mshub-docs/03-contracts.md#2-worker-contract-hub--model-entry)).
  - `400`: no prompt; box values not a multiple of 4, box inverted or outside the image;
    threshold outside 0–1; unreadable image.
  - `500`: model error (e.g. not enough VRAM); the worker stays up.
