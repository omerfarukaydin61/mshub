"""SAM 3.1 checkpoint'i, resmi `sam3` paketinin görüntü modeliyle (karar 0009).

Yalnız konteynerde (Linux + CUDA) içe aktarılır; torch ve sam3 host'ta kurulu değildir.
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

# 3.1 checkpoint'inde yalnız görüntü omurgasının attığı (scalp=1) 0,5x seviyesi yoktur.
# Başka bir eksik anahtar, sam3 commit'i ile checkpoint'in uyuşmadığını gösterir.
ALLOWED_MISSING_PREFIX = "backbone.vision_backbone.convs.3."


class Sam3Segmenter:
    def __init__(self, processor: Sam3Processor, info: dict) -> None:
        self.processor = processor
        self.info = info

    def segment(self, image: Image.Image, query: Query) -> Segmentation:
        """Bir görüntü ve istemler → örnekler. Tek iş parçacığında, sırayla çağrılır."""
        width, height = image.size
        started = time.perf_counter()
        # autocast iş parçacığına özeldir: her çağrıda bu iş parçacığında açılır.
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
    """Checkpoint'i bağlı HF cache'ten bulur (HF_HUB_OFFLINE=1), modeli GPU'ya yükler."""
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA yok: konteyner GPU'suz başlatılmış")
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
            f"checkpoint görüntü modeline uymuyor: {len(bad)} eksik anahtar, ör. {bad[:5]}"
        )
    log.info(
        "ağırlıklar yüklendi: %d tensör, %d kullanılmayan, izinli eksik %d",
        len(detector),
        len(unexpected),
        len(missing),
    )
    del state, detector
    model.eval()

    processor = Sam3Processor(model, device="cuda")
    warm_up(processor)
    log.info(
        "model hazır: %.1f sn, VRAM %.2f GB",
        time.perf_counter() - started,
        torch.cuda.memory_allocated() / 2**30,
    )
    return Sam3Segmenter(processor, {"model": {"repo": repo, "revision": revision}})


def warm_up(processor: Sam3Processor) -> None:
    """İlk gerçek isteğin CUDA çekirdek seçimini beklememesi için bir boş geçiş."""
    blank = Image.fromarray(np.zeros((64, 64, 3), dtype=np.uint8))
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
        processor.set_text_prompt("object", processor.set_image(blank))
    torch.cuda.empty_cache()
