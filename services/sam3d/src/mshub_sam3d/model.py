"""SAM 3D Objects inference: imported only in the container.

Weights come from the read-only HF cache (`HF_HUB_OFFLINE=1`): the `checkpoints/` folder of
`facebook/sam-3d-objects`, and MoGe for depth. Upstream puts all models (~13 GB, fp32) on the GPU
at once (official requirement: 32 GB VRAM). Here the models are built on the CPU; each model moves
to the GPU right before it is called, and the one on the GPU at that moment moves to the CPU. Peak
VRAM stays bounded by the largest single model (the sparse structure generator) and its working
memory.
"""

from __future__ import annotations

import ctypes
import logging
import os
import tempfile
import time
from pathlib import Path
from typing import Any

import torch
from huggingface_hub import snapshot_download
from hydra.utils import instantiate
from omegaconf import DictConfig, ListConfig, OmegaConf
from PIL import Image

from mshub_sam3d.core import Query, Reconstruction

os.environ.setdefault("LIDRA_SKIP_INIT", "true")  # upstream: sam3d_objects/__init__.py

from sam3d_objects.pipeline.inference_pipeline_pointmap import (
    InferencePipelinePointMap,
)

log = logging.getLogger("mshub_sam3d")

PIPELINE = "checkpoints/pipeline.yaml"
# Hydra targets only from these packages: the config file must not run arbitrary code
# (same as the whitelist in upstream's notebook/inference.py).
ALLOWED_TARGETS = {"sam3d_objects", "torch", "torchvision", "moge"}


def snapshot_revision(path: str) -> str | None:
    parts = Path(path).parts
    if "snapshots" in parts:
        index = parts.index("snapshots")
        if index + 1 < len(parts):
            return parts[index + 1]
    return None


def release_ram() -> None:
    """Returns freed memory to the operating system (glibc `malloc_trim`)."""
    ctypes.CDLL("libc.so.6").malloc_trim(0)


def check_targets(node: Any, where: str = "") -> None:
    if isinstance(node, DictConfig):
        for key, value in node.items_ex(resolve=False):
            if key == "_target_" and str(value).split(".", 1)[0] not in ALLOWED_TARGETS:
                raise RuntimeError(f"pipeline.yaml: target not allowed: {value} ({where})")
            check_targets(value, f"{where}.{key}")
    elif isinstance(node, ListConfig):
        for i, value in enumerate(node):
            check_targets(value, f"{where}[{i}]")


class Swapper:
    """One model on the GPU at a time: each model moves to the GPU right before its `forward`."""

    def __init__(self, device: torch.device) -> None:
        self.device = device
        self.current: torch.nn.Module | None = None
        self.moves = 0

    def attach(self, module: torch.nn.Module | None) -> None:
        if module is not None:
            module.register_forward_pre_hook(self._before)

    def _before(self, module: torch.nn.Module, _args: Any) -> None:
        if module is self.current:
            return
        if self.current is not None:
            self.current.to("cpu")
        module.to(self.device)
        self.current = module
        self.moves += 1

    def park(self) -> None:
        """Moves the model on the GPU to the CPU after the job: idle VRAM is ~ MoGe only."""
        if self.current is not None:
            self.current.to("cpu")
            self.current = None
        torch.cuda.empty_cache()


class Pipeline(InferencePipelinePointMap):
    """Models are built on the CPU (upstream: directly on the GPU, in `with self.device:`)."""

    def instantiate_and_load_from_pretrained(self, config, ckpt_path, **kwargs):
        kwargs["device"] = "cpu"
        with torch.device("cpu"):
            return super().instantiate_and_load_from_pretrained(config, ckpt_path, **kwargs)


class Sam3D:
    def __init__(self, pipeline: Pipeline, swapper: Swapper, info: dict[str, Any]) -> None:
        self.pipeline = pipeline
        self.swapper = swapper
        self.info = info

    def reconstruct(self, rgba: Image.Image, query: Query) -> Reconstruction:
        import numpy as np

        torch.cuda.reset_peak_memory_stats()
        started = time.perf_counter()
        try:
            output = self.pipeline.run(
                np.asarray(rgba),
                None,
                query.seed,
                stage1_only=False,
                with_mesh_postprocess=False,
                with_texture_baking=False,
                with_layout_postprocess=False,
                use_vertex_color=True,
                stage1_inference_steps=query.steps,
                stage2_inference_steps=query.steps,
            )
        finally:
            self.swapper.park()
        generated = time.perf_counter()

        mesh = output["glb"]
        glb = mesh.export(file_type="glb")
        gs = output["gs"]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "splat.ply")
            gs.save_ply(path)
            ply = Path(path).read_bytes()
        pose = {
            key: output[key].detach().float().cpu().reshape(-1).tolist()
            for key in ("translation", "rotation", "scale")
        }
        pose["scale"] = pose["scale"][:1]  # same on all three axes (upstream averages it)
        release_ram()
        return Reconstruction(
            glb=glb,
            ply=ply,
            faces=len(mesh.faces),
            vertices=len(mesh.vertices),
            gaussians=int(gs.get_xyz.shape[0]),
            pose=pose,
            info={
                **self.info,
                "timings_ms": {
                    "generate": round((generated - started) * 1000),
                    "export": round((time.perf_counter() - generated) * 1000),
                },
                "peak_vram_gb": round(torch.cuda.max_memory_reserved() / 2**30, 2),
            },
        )


def load(repo: str, depth_repo: str) -> Sam3D:
    started = time.perf_counter()
    root = snapshot_download(repo, allow_patterns=["checkpoints/*"], local_files_only=True)
    config_file = os.path.join(root, PIPELINE)
    config = OmegaConf.load(config_file)
    check_targets(config)

    depth = config.depth_model.model.get("pretrained_model_name_or_path")
    if depth != depth_repo:
        raise RuntimeError(
            f"pipeline.yaml has depth model {depth!r}, the manifest says {depth_repo!r}"
        )
    config._target_ = f"{Pipeline.__module__}.{Pipeline.__qualname__}"
    config.rendering_engine = "pytorch3d"  # no nvdiffrast in the image; render path unused
    config.compile_model = False
    config.workspace_dir = os.path.dirname(config_file)

    pipeline: Pipeline = instantiate(config, _convert_="none")
    release_ram()

    swapper = Swapper(pipeline.device)
    for model in pipeline.models.values():
        swapper.attach(model)
    for embedder in pipeline.condition_embedders.values():
        swapper.attach(embedder)
    torch.cuda.empty_cache()
    log.info(
        "SAM 3D Objects loaded (%.0f s); idle VRAM %.1f GB",
        time.perf_counter() - started,
        torch.cuda.memory_reserved() / 2**30,
    )
    return Sam3D(
        pipeline,
        swapper,
        {
            "model": {"repo": repo, "revision": snapshot_revision(config_file)},
            "depth_model": {"repo": depth_repo},
        },
    )
