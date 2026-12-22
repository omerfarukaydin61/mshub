# services/hunyuan3d

English · [Türkçe](README.tr.md)

3D mesh (GLB or OBJ) from an image of a single object. The shape is generated with
Hunyuan3D-2.1; with `--texture`, Hunyuan3D-2.0's painting model generates the texture and embeds
it in the GLB. Choice of versions:
[../../mshub-docs/decisions/0010-hunyuan3d-shape-2-1-texture-2-0.md](../../mshub-docs/decisions/0010-hunyuan3d-shape-2-1-texture-2-0.md).

Kind: **model entry**. It is not a compose service: the hub builds, starts and stops it according
to `mshub.yaml`. The image and container name is `mshub-hunyuan3d`
([../../mshub-docs/decisions/0003-manifest-based-entries.md](../../mshub-docs/decisions/0003-manifest-based-entries.md)).

## Running

```bash
hf download tencent/Hunyuan3D-2.1 --include "hunyuan3d-dit-v2-1/*"   # once
hf download tencent/Hunyuan3D-2 --include "hunyuan3d-delight-v2-0/*" --include "hunyuan3d-paint-v2-0/*"
mshub info hunyuan3d
mshub run hunyuan3d --image mug.png
mshub run hunyuan3d --image mug.png --texture
mshub run hunyuan3d --image mug.png --octree_resolution 384 --format obj
```

Development (on the host only the contract layer is installed; torch and the model code are
Linux-only):

```bash
uv sync && uv run pytest        # unit tests with a fake generator
mshub build hunyuan3d           # image: built by the hub
```

## Structure

| Module | Role |
|---|---|
| `src/mshub_hunyuan3d/app.py` | worker contract: `/healthz`, `/api/infer`; the model loads in the background |
| `src/mshub_hunyuan3d/core.py` | settings validation, EXIF orientation, background decision, faint alpha cleanup, result zip (torch-free) |
| `src/mshub_hunyuan3d/model.py` | shape: loads the checkpoint from the HF cache with `from_single_file`, rembg, warm-up; texture: builds the painting pipeline, shape↔texture swap |

Pinned:
- torch 2.11.0 and torchvision 0.26.0, from PyTorch's cu130 index (`pyproject.toml` + `uv.lock`);
- transformers < 5: 5.x renamed the DINOv2 layers, the 2.1 checkpoint is saved with the old names;
- for `pymeshlab`'s bundled Qt/OpenGL libraries, the runtime stage installs `libgl1` and its
  helpers (no display is opened, they are only needed for the import);
- `hy3dshape` and `hy3dgen` are not packages. The Dockerfile puts them into `/opt/hunyuan` with a
  sparse clone (`PYTHONPATH`): `hy3dshape` from `Tencent-Hunyuan/Hunyuan3D-2.1` `82920d6`, and only
  `hy3dgen.texgen` from `Tencent-Hunyuan/Hunyuan3D-2` `f8db630`;
- `custom_rasterizer` (a CUDA extension) is built as a wheel for the RTX 20–50 architectures in a
  separate stage on `nvidia/cuda:13.0.2-devel` (same major version as the CUDA of torch cu130) and
  installed into the venv; the compiler does not enter the runtime image. The C++ module of
  `differentiable_renderer` is not compiled: upstream too uses the pure Python
  `mesh_processor.py` next to it;
- rembg's `u2net.onnx` is downloaded at build time and its md5 is verified
  (`U2NET_HOME=/opt/rembg`); the container does not access the internet at runtime.

Upstream's `from_pretrained` tries to copy the model to `~/.cache/hy3dgen`. Instead, the worker
locates the files in the read-only cache with `hf_hub_download` and loads them with
`from_single_file`. The DiT checkpoint carries the model, the VAE and the image encoder together;
no separate VAE folder is needed.

Differences from upstream, all found in live runs:
- Surface extraction runs with `num_chunks=20000`. Gradio's 200000 raises peak VRAM to 13.7 GB;
  20000 takes the same time and gives the same mesh at 8.7 GB.
- rembg's soft mask leaves almost invisible alpha (≤ 8/255) in the background; hy3dshape took it
  for part of the object and generated a ground plate under it. After removal those pixels become
  fully transparent.
- The painting pipeline is built component by component from pinned classes instead of
  `from_pretrained(custom_pipeline=…)`: diffusers 0.43 does not run `unet/modules.py` from the
  weights folder without `trust_remote_code`; this way no code runs from the HF cache.
- The shape and texture models do not fit into 16 GB together; 2.0's `--low_vram_mode` (CPU
  offload) does not work with this code. A swap is used instead: the texture models are loaded
  into RAM on the first texture request; during a request the shape model moves to RAM and the
  texture models to the GPU, and the reverse after painting.
  `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` reduces fragmentation.
- `malloc_trim` after loading and after the swap: the process was holding on to freed memory (RSS
  12.8 → 8.6 GB); the Docker VM's RAM is limited, and the held memory was eating into the page
  cache of the weight files and into swap space.
- Before texturing, the mesh is reduced to 40 thousand triangles (the default of upstream's
  `FaceReducer`).

## Measurements (RTX 5070 Ti, octree 256, 50 steps)

| | |
|---|---|
| first start (reading weights + warm-up) | 100–123 s; longer if the files are not in the page cache |
| warm request, no texture | ~35 s (shape ~34 s, background removal ≤ 0.4 s) |
| warm request, textured | ~75 s: shape 34, triangle reduction 2.5–3, swap 8–11 + 6, painting 21–24 s |
| first texture request | +40 s (texture models into RAM) |
| VRAM | loaded ~7.4 GB; peak ~8.7 GB for shape, ~11.2 GB for texture |
| RAM (container) | ~10 GB steady after texturing; ~20 GB momentarily while the texture models load for the first time |
| output | no texture: 300–320 thousand triangles, GLB ~5.5 MB; textured: 40 thousand triangles, 2048² texture, GLB ~2.9 MB |

The Docker VM has 24 GB of RAM (`.wslconfig`). Once texturing has been used, hunyuan3d holds
~10 GB; if other large entries (comfyui) are running at the same time, the VM falls back to swap
space, and loading and swapping models get slower.

Background removal has u2net's limits: a white part on a white background (e.g. a sign) may not be
separated from the background. For such images it is best to provide a PNG whose background has
already been removed (transparent); removal is skipped for transparent images anyway.

## Environment variables

The hub provides them from the manifest when it creates the container.

| Variable | Example | Description |
|---|---|---|
| `MSHUB_WORKER_PORT` | `8000` | listening port |
| `HF_HUB_CACHE` | `/hf/hub` | HF hub cache, mounted read-only |
| `HF_HUB_OFFLINE` | `1` | weight downloads disabled |
| `MSHUB_HUNYUAN3D_SHAPE_REPO` | `tencent/Hunyuan3D-2.1` | HF repo of the shape model |
| `MSHUB_HUNYUAN3D_SHAPE_SUBFOLDER` | `hunyuan3d-dit-v2-1` | model folder in the repo |
| `MSHUB_HUNYUAN3D_TEXTURE_REPO` | `tencent/Hunyuan3D-2` | HF repo of the texture models (`hunyuan3d-delight-v2-0/`, `hunyuan3d-paint-v2-0/`) |

## Endpoints

- `GET /healthz` — 200 once the model is loaded and warmed up, 503 before that. If loading fails,
  the process exits; the reason stays in the logs.
- `POST /api/infer` — multipart `params` + `image` → zip
  ([03-contracts.md §2](../../mshub-docs/03-contracts.md#2-worker-contract-hub--model-entry)).
