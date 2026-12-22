# services/sam3d

English · [Türkçe](README.tr.md)

A masked object in an image, in 3D: a vertex-coloured mesh (GLB), a gaussian splat (PLY) and the
object's place relative to the camera. Meta's SAM 3D Objects model; setup and VRAM choices:
[../../mshub-docs/decisions/0012-sam3d-objects.md](../../mshub-docs/decisions/0012-sam3d-objects.md).

Kind: **model entry**. It is not a compose service: the hub builds, starts and stops it according
to `mshub.yaml`. The image and container name is `mshub-sam3d`
([../../mshub-docs/decisions/0003-manifest-based-entries.md](../../mshub-docs/decisions/0003-manifest-based-entries.md)).

## Running

```bash
# once: facebook/sam-3d-objects is gated, request access on Hugging Face first
hf download facebook/sam-3d-objects --include "checkpoints/*"
hf download Ruicheng/moge-vitl
mshub info sam3d
mshub run sam3 --image room.jpg --prompt "chair" --out chair     # mask
mshub run sam3d --image room.jpg --mask chair/masks/0.png
mshub run sam3d --image mug.png                                  # image with a transparent background
```

Development (on the host only the contract layer is installed; torch and the model code are
Linux-only):

```bash
uv sync && uv run pytest        # unit tests with a fake model
mshub build sam3d               # image: built by the hub
```

## Structure

| Module | Role |
|---|---|
| `src/mshub_sam3d/app.py` | worker contract: `/healthz`, `/api/infer`; the model loads in the background |
| `src/mshub_sam3d/core.py` | settings validation, EXIF orientation, writing the mask into the alpha channel, result zip (torch-free) |
| `src/mshub_sam3d/model.py` | setup from `pipeline.yaml` (target whitelist), keeping the models on the CPU and moving them to the GPU in turn, GLB/PLY export |

Pinned:
- torch 2.8.0 and torchvision 0.23.0, from PyTorch's cu128 index; kaolin 0.18.0 from NVIDIA's
  `torch-2.8.0_cu128` wheel page (`pyproject.toml` + `uv.lock`). Upstream is pinned to torch
  2.5.1 cu121, which has no `sm_120`;
- `spconv-cu126` 2.3.8 (sparse convolution) works with torch's CUDA 12.8 runtime;
- MoGe from the commit upstream pins, `a8c3734`;
- `sam3d_objects` is not installed as a package: the Dockerfile puts only the source directory
  from `facebookresearch/sam-3d-objects` `f91db41` into `/opt/sam3d` (`PYTHONPATH`);
- pytorch3d (`75ebeea`) and gsplat (`2323de5`) are built as wheels for the RTX 20–50 architectures
  in a separate stage on `nvidia/cuda:12.8.1-devel`; the compiler does not enter the runtime image;
- dinov2's code (`7764ea0`) is in the image, in the torch.hub cache (`TORCH_HOME=/opt/torch`): the
  condition encoder loads it with `torch.hub.load`, the container does not access GitHub;
- the attention layers run on torch's `sdpa` (upstream's default): flash-attn and xformers are not
  needed;
- for the libraries that open3d and pyvista load on import, the runtime stage installs `libegl1`,
  `libusb-1.0-0` and their helpers (no display is opened).

Differences from upstream:
- Upstream builds all models (~13 GB, fp32) on the GPU; the official requirement is 32 GB VRAM.
  The worker builds the models on the CPU, moves each model to the GPU right before it is called
  and moves the one on the GPU at that moment to the CPU; after the job only MoGe stays on the GPU.
- `notebook/inference.py` is not used (it needs gradio, the kaolin visualizer and `CONDA_PREFIX`);
  the same call (`with_mesh_postprocess=False`, `use_vertex_color=True`) is made here.
- Hydra targets are checked against upstream's whitelist (`sam3d_objects`, `torch`,
  `torchvision`, `moge`).
