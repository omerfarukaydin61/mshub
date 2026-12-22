"""Hunyuan3D shape (2.1) and texture (2.0) generation (decision 0010): container-only import.

Weights come from the read-only HF cache (`HF_HUB_OFFLINE=1`). Upstream's `from_pretrained`
methods try to copy the model to `~/.cache/hy3dgen`; instead, the files are located in the cache.

- Shape: the DiT checkpoint carries the model, the VAE and the image encoder (DINOv2) together;
  loaded with `from_single_file`, onto the GPU at startup.
- Texture: the delight + paint models are loaded into RAM on the first texture request. During
  a request the shape model moves to RAM and the texture models to the GPU; the reverse after
  painting (the two do not fit into 16 GB together).
"""

from __future__ import annotations

import contextlib
import ctypes
import io
import logging
import os
import time
from pathlib import Path
from typing import Any

import torch
from diffusers import AutoencoderKL, DDIMScheduler, EulerAncestralDiscreteScheduler
from huggingface_hub import hf_hub_download, snapshot_download
from hy3dgen.texgen import Hunyuan3DPaintPipeline, Hunyuan3DTexGenConfig
from hy3dgen.texgen.hunyuanpaint.pipeline import HunyuanPaintPipeline
from hy3dgen.texgen.hunyuanpaint.unet.modules import UNet2p5DConditionModel
from hy3dgen.texgen.utils.dehighlight_utils import Light_Shadow_Remover
from hy3dgen.texgen.utils.multiview_utils import Multiview_Diffusion_Net
from hy3dshape.pipelines import Hunyuan3DDiTFlowMatchingPipeline
from hy3dshape.postprocessors import FaceReducer
from PIL import Image, ImageDraw
from rembg import new_session, remove
from transformers import CLIPImageProcessor, CLIPTextModel, CLIPTokenizer

from mshub_hunyuan3d.core import Query, Shape, clear_faint_alpha

log = logging.getLogger("mshub_hunyuan3d")

CHECKPOINT = "model.fp16.ckpt"
CONFIG = "config.yaml"
# Number of points processed at once during surface extraction. Measured (octree 256, 50 steps):
# gradio's 200000 raises peak VRAM to 13.7 GB; 20000 gives the same time and mesh at 8.7 GB.
NUM_CHUNKS = 20_000

DELIGHT = "hunyuan3d-delight-v2-0"
PAINT = "hunyuan3d-paint-v2-0"
# Before texturing the mesh is reduced to this many triangles (upstream FaceReducer's default;
# the gradio apps do the same): UV unwrapping (xatlas) and painting expect this size.
TEXTURE_FACES = 40_000


def snapshot_revision(path: str) -> str | None:
    """Extracts the commit from a `…/snapshots/<commit>/…` path."""
    parts = Path(path).parts
    if "snapshots" in parts:
        index = parts.index("snapshots")
        if index + 1 < len(parts):
            return parts[index + 1]
    return None


def warmup_image() -> Image.Image:
    """A white circle on transparent ground: a simple object without background for warm-up."""
    image = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((64, 64, 192, 192), fill=(255, 255, 255, 255))
    return image


def release_ram() -> None:
    """Returns freed memory chunks to the operating system (glibc `malloc_trim`).

    The fp32 → fp16 conversions during loading and the copies during the swap keep freed space
    in the process: measured (Phase 6) RSS 12.8 GB → 8.6 GB. The Docker VM's RAM is limited;
    every GB held comes out of the page cache (weight files) and swap space.
    """
    ctypes.CDLL("libc.so.6").malloc_trim(0)


def ms_since(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


class Multiview(Multiview_Diffusion_Net):
    """Upstream's multiview painting network, built from the pinned classes in the image.

    Upstream uses `DiffusionPipeline.from_pretrained(custom_pipeline=…)`; diffusers 0.43 does not
    run `unet/modules.py` from the weights folder without `trust_remote_code`. Here the components
    are loaded one by one: no code runs from the HF cache. `__call__` is upstream's.
    """

    def __init__(self, config: Hunyuan3DTexGenConfig) -> None:
        self.device = config.device
        self.view_size = 512
        path = config.multiview_ckpt_path
        f16 = {"torch_dtype": torch.float16}
        pipeline = HunyuanPaintPipeline(
            vae=AutoencoderKL.from_pretrained(path, subfolder="vae", **f16),
            text_encoder=CLIPTextModel.from_pretrained(path, subfolder="text_encoder", **f16),
            tokenizer=CLIPTokenizer.from_pretrained(path, subfolder="tokenizer"),
            unet=UNet2p5DConditionModel.from_pretrained(os.path.join(path, "unet"), **f16),
            scheduler=DDIMScheduler.from_pretrained(path, subfolder="scheduler"),
            feature_extractor=CLIPImageProcessor.from_pretrained(
                path, subfolder="feature_extractor"
            ),
        )
        # upstream's setting for `hunyuanpaint` (not turbo)
        pipeline.scheduler = EulerAncestralDiscreteScheduler.from_config(
            pipeline.scheduler.config, timestep_spacing="trailing"
        )
        pipeline.set_progress_bar_config(disable=True)
        self.pipeline = pipeline.to(self.device)


class Painter(Hunyuan3DPaintPipeline):
    """Upstream texture pipeline; models are built on `config.device` (RAM), moved with `move`."""

    def load_models(self) -> None:
        self.models["delight_model"] = Light_Shadow_Remover(self.config)
        self.models["multiview_model"] = Multiview(self.config)

    def move(self, device: str) -> None:
        for model in self.models.values():
            model.device = device
            model.pipeline.to(device)


def load_painter(repo: str) -> tuple[Painter, dict[str, Any]]:
    root = snapshot_download(repo, allow_patterns=[f"{DELIGHT}/*", f"{PAINT}/*"])
    missing = [name for name in (DELIGHT, PAINT) if not os.path.isdir(os.path.join(root, name))]
    if missing:
        patterns = " ".join(f'--include "{name}/*"' for name in (DELIGHT, PAINT))
        raise RuntimeError(
            f"texture weights missing from the cache ({', '.join(missing)}): "
            f"hf download {repo} {patterns}"
        )
    config = Hunyuan3DTexGenConfig(os.path.join(root, DELIGHT), os.path.join(root, PAINT), PAINT)
    config.device = "cpu"  # does not fit together with the shape model on the GPU
    info = {"repo": repo, "subfolders": [DELIGHT, PAINT], "revision": snapshot_revision(root)}
    return Painter(config), info


class Hunyuan3DShape:
    def __init__(
        self, pipeline: Any, session: Any, model_info: dict[str, Any], texture_repo: str
    ) -> None:
        self.pipeline = pipeline
        self.session = session
        self.model_info = model_info
        self.texture_repo = texture_repo
        self.painter: Painter | None = None
        self.texture_info: dict[str, Any] = {}

    def generate(self, image: Image.Image, query: Query, remove_bg: bool) -> Shape:
        timings: dict[str, int] = {}
        started = time.perf_counter()
        if remove_bg:
            rgba = remove(image.convert("RGB"), session=self.session, bgcolor=[255, 255, 255, 0])
            rgba = clear_faint_alpha(rgba)
        else:
            rgba = image.convert("RGBA")
        timings["remove_bg"] = ms_since(started)

        started = time.perf_counter()
        generator = torch.Generator().manual_seed(query.seed)
        with torch.inference_mode():
            meshes = self.pipeline(
                image=rgba,
                num_inference_steps=query.steps,
                guidance_scale=query.guidance,
                generator=generator,
                octree_resolution=query.octree_resolution,
                num_chunks=NUM_CHUNKS,
                enable_pbar=False,
            )
        torch.cuda.empty_cache()
        timings["shape"] = ms_since(started)
        mesh = meshes[0]
        if mesh is None or len(mesh.faces) == 0:
            raise RuntimeError(
                "no surface could be extracted (empty mesh); try a different image, --seed or "
                "more --steps"
            )

        info: dict[str, Any] = {"model": self.model_info}
        if query.texture:
            mesh = self.texture(mesh, rgba, timings)
            info["texture_model"] = self.texture_info

        started = time.perf_counter()
        exported = mesh.export(file_type=query.format)
        data = exported.encode("utf-8") if isinstance(exported, str) else exported
        timings["export"] = ms_since(started)

        return Shape(
            data=data,
            faces=len(mesh.faces),
            vertices=len(mesh.vertices),
            image=rgba,
            background_removed=remove_bg,
            info={**info, "timings_ms": timings},
        )

    def texture(self, mesh: Any, rgba: Image.Image, timings: dict[str, int]) -> Any:
        if self.painter is None:
            started = time.perf_counter()
            self.painter, self.texture_info = load_painter(self.texture_repo)
            release_ram()
            timings["texture_load"] = ms_since(started)
            log.info("texture models loaded into RAM (%.1f s)", timings["texture_load"] / 1000)
        painter = self.painter

        started = time.perf_counter()
        mesh = FaceReducer()(mesh, max_facenum=TEXTURE_FACES)
        timings["face_reduce"] = ms_since(started)

        started = time.perf_counter()
        self.pipeline.to("cpu")
        torch.cuda.empty_cache()
        try:
            painter.move("cuda")
            release_ram()
            timings["swap_in"] = ms_since(started)
            started = time.perf_counter()
            mesh = painter(mesh, image=rgba)  # upstream uses no_grad internally
            timings["texture"] = ms_since(started)
        finally:
            # the shape model returns to the GPU even on error, so every request starts the same way
            started = time.perf_counter()
            painter.move("cpu")
            torch.cuda.empty_cache()
            self.pipeline.to("cuda")
            release_ram()
            timings["swap_out"] = ms_since(started)
        return mesh


def load(repo: str, subfolder: str, texture_repo: str) -> Hunyuan3DShape:
    started = time.perf_counter()
    config_path = hf_hub_download(repo, f"{subfolder}/{CONFIG}")
    ckpt_path = hf_hub_download(repo, f"{subfolder}/{CHECKPOINT}")
    log.info("checkpoint: %s", ckpt_path)
    pipeline = Hunyuan3DDiTFlowMatchingPipeline.from_single_file(
        ckpt_path, config_path, device="cuda", dtype=torch.float16
    )
    # The rembg model is in the image (U2NET_HOME); if missing, rembg tries to download it and
    # fails offline.
    session = new_session("u2net")
    model_info = {"repo": repo, "subfolder": subfolder, "revision": snapshot_revision(ckpt_path)}
    shape = Hunyuan3DShape(pipeline, session, model_info, texture_repo)
    log.info("weights loaded (%.1f s); warming up", time.perf_counter() - started)

    # Warm-up: CUDA kernels should compile at startup, not on the first request. The 2-step
    # result has no surface; hy3dshape catches that and prints a traceback to stderr: that output
    # is swallowed during warm-up.
    with torch.inference_mode(), contextlib.redirect_stderr(io.StringIO()):
        pipeline(
            image=warmup_image(),
            num_inference_steps=2,
            generator=torch.Generator().manual_seed(0),
            octree_resolution=64,
            num_chunks=NUM_CHUNKS,
            enable_pbar=False,
        )
    torch.cuda.empty_cache()
    release_ram()
    log.info(
        "model ready (%.1f s, VRAM %.1f GB)",
        time.perf_counter() - started,
        torch.cuda.memory_allocated() / 1e9,
    )
    return shape
