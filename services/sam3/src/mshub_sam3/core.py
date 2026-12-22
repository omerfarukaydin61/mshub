"""Request validation and the result zip: torch-free (numpy + Pillow), tested on the host.

The model layer (`model.py`) is a `Segmenter`: it takes the image and the prompts and returns a
mask / box / score per instance. This module validates the prompt and turns the outputs into
the zip of 03 §2.
"""

from __future__ import annotations

import io
import json
import math
import zipfile
from dataclasses import dataclass, field
from typing import Any, Protocol

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

Box = tuple[float, float, float, float]

# Instance colours (overlay): distinct tones, readable on dark and light backgrounds.
PALETTE = [
    (230, 25, 75),
    (60, 180, 75),
    (255, 225, 25),
    (0, 130, 200),
    (245, 130, 48),
    (145, 30, 180),
    (70, 240, 240),
    (240, 50, 230),
    (210, 245, 60),
    (250, 190, 212),
    (0, 128, 128),
    (220, 190, 255),
    (170, 110, 40),
    (128, 0, 0),
    (170, 255, 195),
]
MASK_ALPHA = 0.5


class BadRequest(ValueError):
    """User input is semantically wrong: the worker returns 400, the CLI prints the message."""


@dataclass(frozen=True)
class Query:
    prompt: str | None
    boxes: list[Box]
    exclude: list[Box]
    threshold: float


@dataclass
class Segmentation:
    """`masks`: (N, H, W) bool · `boxes`: (N, 4) pixels x1,y1,x2,y2 · `scores`: (N,)."""

    masks: np.ndarray
    boxes: np.ndarray
    scores: np.ndarray
    info: dict[str, Any] = field(default_factory=dict)


class Segmenter(Protocol):
    def segment(self, image: Image.Image, query: Query) -> Segmentation: ...


def parse_query(params: dict[str, Any], width: int, height: int) -> Query:
    """The hub has validated the types; the meaning is checked here (03 §2)."""
    prompt = params.get("prompt")
    if prompt is not None and not isinstance(prompt, str):
        raise BadRequest("'prompt' must be text")
    prompt = (prompt or "").strip() or None
    boxes = parse_boxes(params.get("box"), "box", width, height)
    exclude = parse_boxes(params.get("exclude"), "exclude", width, height)
    if prompt is None and not boxes:
        raise BadRequest("no prompt: give --prompt (text) or --box (example box)")
    threshold = params.get("threshold", 0.5)
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        raise BadRequest("'threshold' must be a number")
    if not 0.0 <= threshold <= 1.0:
        raise BadRequest(f"--threshold must be between 0 and 1 (given: {threshold})")
    return Query(prompt=prompt, boxes=boxes, exclude=exclude, threshold=float(threshold))


def parse_boxes(value: Any, name: str, width: int, height: int) -> list[Box]:
    """Flat list of numbers → boxes of 4; clipped to the image, an empty box is rejected."""
    if value is None:
        return []
    if not isinstance(value, list) or not all(
        isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in value
    ):
        raise BadRequest(f"--{name} must be a list of numbers: x1,y1,x2,y2")
    if not value or len(value) % 4:
        raise BadRequest(
            f"--{name} needs a multiple of 4 values (x1,y1,x2,y2 per box); given: {len(value)}"
        )
    boxes: list[Box] = []
    for i in range(0, len(value), 4):
        x1, y1, x2, y2 = value[i : i + 4]
        if x2 <= x1 or y2 <= y1:
            raise BadRequest(f"--{name}: x2 > x1 and y2 > y1 required (given: {x1},{y1},{x2},{y2})")
        cx1, cy1 = min(max(x1, 0), width), min(max(y1, 0), height)
        cx2, cy2 = min(max(x2, 0), width), min(max(y2, 0), height)
        if cx2 - cx1 < 1 or cy2 - cy1 < 1:
            raise BadRequest(
                f"--{name}: box {x1},{y1},{x2},{y2} is outside the image ({width}x{height})"
            )
        boxes.append((float(cx1), float(cy1), float(cx2), float(cy2)))
    return boxes


def normalized_cxcywh(box: Box, width: int, height: int) -> list[float]:
    """Pixels x1,y1,x2,y2 → cx,cy,w,h in the [0,1] range that sam3 expects."""
    x1, y1, x2, y2 = box
    return [(x1 + x2) / 2 / width, (y1 + y2) / 2 / height, (x2 - x1) / width, (y2 - y1) / height]


def load_image(data: bytes) -> Image.Image:
    """RGB image with the EXIF orientation applied: masks come out the way the user sees it."""
    try:
        with Image.open(io.BytesIO(data)) as raw:
            image = ImageOps.exif_transpose(raw).convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise BadRequest(f"cannot read image ({exc}); give a jpg, png or webp") from exc
    return image


def order_by_score(seg: Segmentation) -> Segmentation:
    order = np.argsort(-seg.scores, kind="stable")
    return Segmentation(seg.masks[order], seg.boxes[order], seg.scores[order], seg.info)


def build_zip(image: Image.Image, filename: str | None, query: Query, seg: Segmentation) -> bytes:
    """result.json + overlay.png + masks/<i>.png (descending score; id = position)."""
    seg = order_by_score(seg)
    width, height = image.size
    instances: list[dict[str, Any]] = []
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as zf:
        outputs = ["result.json", "overlay.png"]
        for i, (mask, box, score) in enumerate(zip(seg.masks, seg.boxes, seg.scores)):
            path = f"masks/{i}.png"
            zf.writestr(path, png(Image.fromarray(mask.astype(np.uint8) * 255, mode="L")))
            outputs.append(path)
            instances.append(
                {
                    "id": i,
                    "score": round(float(score), 4),
                    "box": [round(float(v), 1) for v in box],
                    "area": int(mask.sum()),
                    "mask": path,
                }
            )
        zf.writestr("overlay.png", png(overlay(image, seg)))
        result = {
            "outputs": outputs,
            "image": {"filename": filename, "width": width, "height": height},
            "prompt": query.prompt,
            "box": [list(b) for b in query.boxes],
            "exclude": [list(b) for b in query.exclude],
            "threshold": query.threshold,
            "count": len(instances),
            "instances": instances,
            **seg.info,
        }
        zf.writestr("result.json", json.dumps(result, ensure_ascii=False, indent=2))
    return buffer.getvalue()


def overlay(image: Image.Image, seg: Segmentation) -> Image.Image:
    """Masks are drawn in a translucent colour, boxes and `id` labels in the same colour."""
    canvas = np.asarray(image, dtype=np.float32).copy()
    colors = [PALETTE[i % len(PALETTE)] for i in range(len(seg.scores))]
    for mask, color in zip(seg.masks, colors):
        canvas[mask] = canvas[mask] * (1 - MASK_ALPHA) + np.array(color) * MASK_ALPHA
    out = Image.fromarray(canvas.clip(0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(out)
    width = max(2, round(max(out.size) / 400))
    font = ImageFont.load_default(size=max(12, round(max(out.size) / 50)))
    for i, (box, color) in enumerate(zip(seg.boxes, colors)):
        x1, y1, x2, y2 = (float(v) for v in box)
        draw.rectangle((x1, y1, x2, y2), outline=color, width=width)
        label = f"{i} {float(seg.scores[i]):.2f}"
        left, top, right, bottom = font.getbbox(label)
        tag_w, tag_h = right - left + 2 * width, bottom - top + 2 * width
        # Label above the box; inside it if there is no room.
        ty = y1 - tag_h if y1 - tag_h >= 0 else y1
        draw.rectangle((x1, ty, x1 + tag_w, ty + tag_h), fill=color)
        draw.text((x1 + width - left, ty + width - top), label, fill=(0, 0, 0), font=font)
    return out


def png(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format="PNG", compress_level=3)
    return buf.getvalue()
