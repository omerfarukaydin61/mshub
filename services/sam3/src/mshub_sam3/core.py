"""İstek doğrulama ve sonuç zip'i: torch'suz (numpy + Pillow), host'ta test edilir.

Model katmanı (`model.py`) bir `Segmenter`'dır: görüntü ve istemleri alır, örnek başına
maske / kutu / skor döner. Burası istemi doğrular ve çıktıları 03 §2'deki zip'e dönüştürür.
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

# Örnek renkleri (bindirme): birbirinden ayrışan, koyu ve açık zeminde okunur tonlar.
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
    """Kullanıcı girdisi anlamca yanlış: worker 400 döner, mesaj CLI'da basılır."""


@dataclass(frozen=True)
class Query:
    prompt: str | None
    boxes: list[Box]
    exclude: list[Box]
    threshold: float


@dataclass
class Segmentation:
    """`masks`: (N, H, W) bool · `boxes`: (N, 4) piksel x1,y1,x2,y2 · `scores`: (N,)."""

    masks: np.ndarray
    boxes: np.ndarray
    scores: np.ndarray
    info: dict[str, Any] = field(default_factory=dict)


class Segmenter(Protocol):
    def segment(self, image: Image.Image, query: Query) -> Segmentation: ...


def parse_query(params: dict[str, Any], width: int, height: int) -> Query:
    """Hub tipleri doğruladı; burada anlam denetlenir (03 §2)."""
    prompt = params.get("prompt")
    if prompt is not None and not isinstance(prompt, str):
        raise BadRequest("'prompt' metin olmalı")
    prompt = (prompt or "").strip() or None
    boxes = parse_boxes(params.get("box"), "box", width, height)
    exclude = parse_boxes(params.get("exclude"), "exclude", width, height)
    if prompt is None and not boxes:
        raise BadRequest("istem yok: --prompt (metin) ya da --box (örnek kutu) verin")
    threshold = params.get("threshold", 0.5)
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        raise BadRequest("'threshold' sayı olmalı")
    if not 0.0 <= threshold <= 1.0:
        raise BadRequest(f"--threshold 0 ile 1 arasında olmalı (verilen: {threshold})")
    return Query(prompt=prompt, boxes=boxes, exclude=exclude, threshold=float(threshold))


def parse_boxes(value: Any, name: str, width: int, height: int) -> list[Box]:
    """Düz sayı listesi → 4'erli kutular; görüntüye kırpılır, boş kutu reddedilir."""
    if value is None:
        return []
    if not isinstance(value, list) or not all(
        isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in value
    ):
        raise BadRequest(f"--{name} sayı listesi olmalı: x1,y1,x2,y2")
    if not value or len(value) % 4:
        raise BadRequest(
            f"--{name} 4'ün katı sayıda değer ister (kutu başına x1,y1,x2,y2); "
            f"verilen: {len(value)}"
        )
    boxes: list[Box] = []
    for i in range(0, len(value), 4):
        x1, y1, x2, y2 = value[i : i + 4]
        if x2 <= x1 or y2 <= y1:
            raise BadRequest(f"--{name}: x2 > x1 ve y2 > y1 olmalı (verilen: {x1},{y1},{x2},{y2})")
        cx1, cy1 = min(max(x1, 0), width), min(max(y1, 0), height)
        cx2, cy2 = min(max(x2, 0), width), min(max(y2, 0), height)
        if cx2 - cx1 < 1 or cy2 - cy1 < 1:
            raise BadRequest(
                f"--{name}: kutu {x1},{y1},{x2},{y2} görüntünün ({width}x{height}) dışında"
            )
        boxes.append((float(cx1), float(cy1), float(cx2), float(cy2)))
    return boxes


def normalized_cxcywh(box: Box, width: int, height: int) -> list[float]:
    """Piksel x1,y1,x2,y2 → sam3'ün beklediği [0,1] aralığında cx,cy,w,h."""
    x1, y1, x2, y2 = box
    return [(x1 + x2) / 2 / width, (y1 + y2) / 2 / height, (x2 - x1) / width, (y2 - y1) / height]


def load_image(data: bytes) -> Image.Image:
    """EXIF yönü uygulanmış RGB görüntü: maskeler kullanıcının gördüğü yönde çıkar."""
    try:
        with Image.open(io.BytesIO(data)) as raw:
            image = ImageOps.exif_transpose(raw).convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise BadRequest(f"görüntü okunamadı ({exc}); jpg, png ya da webp verin") from exc
    return image


def order_by_score(seg: Segmentation) -> Segmentation:
    order = np.argsort(-seg.scores, kind="stable")
    return Segmentation(seg.masks[order], seg.boxes[order], seg.scores[order], seg.info)


def build_zip(image: Image.Image, filename: str | None, query: Query, seg: Segmentation) -> bytes:
    """result.json + overlay.png + masks/<i>.png (skora göre azalan sıra; id = sıra)."""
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
    """Maskeler yarı saydam renkle, kutular ve `id` etiketleri aynı renkle çizilir."""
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
        # Etiket kutunun üstüne; yer yoksa kutunun içine.
        ty = y1 - tag_h if y1 - tag_h >= 0 else y1
        draw.rectangle((x1, ty, x1 + tag_w, ty + tag_h), fill=color)
        draw.text((x1 + width - left, ty + width - top), label, fill=(0, 0, 0), font=font)
    return out


def png(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format="PNG", compress_level=3)
    return buf.getvalue()
