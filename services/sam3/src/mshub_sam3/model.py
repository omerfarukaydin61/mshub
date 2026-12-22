"""SAM 3.1 checkpoint with the image model of the official `sam3` package (decision 0009).

Imported only in the container (Linux + CUDA); torch and sam3 are not installed on the host.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

import numpy as np
import torch
from huggingface_hub import hf_hub_download
from PIL import Image
from sam3.model.sam3_image_processor import Sam3Processor
from sam3.model_builder import build_sam3_image_model

from mshub_sam3.core import Query, Segmentation, normalized_cxcywh

log = logging.getLogger("mshub_sam3")

# The 3.1 checkpoint lacks only the 0.5x level, which the image backbone drops (scalp=1).
# Any other missing key means the sam3 commit and the checkpoint do not match.
ALLOWED_MISSING_PREFIX = "backbone.vision_backbone.convs.3."


class Sam3Segmenter:
    def __init__(self, processor: Sam3Processor, info: dict) -> None:
        self.processor = processor
        self.info = info

    def segment(self, image: Image.Image, query: Query) -> Segmentation:
        """One image and prompts → instances. Called sequentially, one thread at a time."""
        width, height = image.size
        started = time.perf_counter()
        # autocast is per thread: it is enabled in this thread on every call.
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
            self.processor.confidence_threshold = query.threshold
            state = self.processor.set_image(image)
            if query.prompt is not None:
                state = self.processor.set_text_prompt(query.prompt, state)
            prompts = [(b, True) for b in query.boxes] + [(b, False) for b in query.exclude]
            for box, positive in prompts:
                state = self.processor.add_geometric_prompt(
                    normalized_cxcywh(box, width, height), positive, state
                )
            masks = state["masks"].squeeze(1).cpu().numpy().astype(bool)
            boxes = state["boxes"].float().cpu().numpy()
            scores = state["scores"].float().cpu().numpy()
        del state
        torch.cuda.empty_cache()
        info = {**self.info, "inference_ms": round((time.perf_counter() - started) * 1000)}
        return Segmentation(
            masks=masks.reshape(-1, height, width),
            boxes=boxes.reshape(-1, 4),
            scores=scores.reshape(-1),
            info=info,
        )


def load(repo: str, filename: str) -> Sam3Segmenter:
    """Finds the checkpoint in the mounted HF cache (HF_HUB_OFFLINE=1), loads it onto the GPU."""
    if not torch.cuda.is_available():
        raise RuntimeError("no CUDA: the container was started without a GPU")
    started = time.perf_counter()
    path = hf_hub_download(repo_id=repo, filename=filename)
    revision = Path(path).parent.name
    log.info("checkpoint: %s (%s)", path, revision)

    model = build_sam3_image_model(checkpoint_path=None, load_from_HF=False, device="cuda")
    state = torch.load(path, map_location="cpu", weights_only=True, mmap=True)
    if "model" in state and isinstance(state["model"], dict):
        state = state["model"]
    detector = {
        k.removeprefix("detector."): v for k, v in state.items() if k.startswith("detector.")
    }
    missing, unexpected = model.load_state_dict(detector, strict=False)
    bad = [k for k in missing if not k.startswith(ALLOWED_MISSING_PREFIX)]
    if bad:
        raise RuntimeError(
            f"checkpoint does not match the image model: {len(bad)} missing keys, e.g. {bad[:5]}"
        )
    log.info(
        "weights loaded: %d tensors, %d unused, %d allowed missing",
        len(detector),
        len(unexpected),
        len(missing),
    )
    del state, detector
    model.eval()

    processor = Sam3Processor(model, device="cuda")
    warm_up(processor)
    log.info(
        "model ready: %.1f s, VRAM %.2f GB",
        time.perf_counter() - started,
        torch.cuda.memory_allocated() / 2**30,
    )
    return Sam3Segmenter(processor, {"model": {"repo": repo, "revision": revision}})


def warm_up(processor: Sam3Processor) -> None:
    """One blank pass, so the first real request does not wait for CUDA kernel selection."""
    blank = Image.fromarray(np.zeros((64, 64, 3), dtype=np.uint8))
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
        processor.set_text_prompt("object", processor.set_image(blank))
    torch.cuda.empty_cache()
