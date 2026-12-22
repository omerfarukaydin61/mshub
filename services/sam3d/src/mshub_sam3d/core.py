"""İstek doğrulama, görüntü + maske birleştirme ve sonuç zip'i: torch'suz, host'ta test edilir.

Model katmanı (`model.py`) bir `Reconstructor`'dır: nesnenin maskesi alfa kanalında olan RGBA
görüntüyü ve ayarları alır, mesh (GLB), gaussian splat (PLY) ve nesnenin sahnedeki yerini
döner. Burası ayarları doğrular, maskeyi görüntüye işler ve çıktıları 03 §2'deki zip'e çevirir.
"""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass, field
from typing import Any, Protocol

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

STEPS_RANGE = (1, 50)
SEED_MAX = 2**32 - 1
MASK_THRESHOLD = 127  # maske gri tonluysa bunun üstü nesne
MIN_MASK_PIXELS = 64


class BadRequest(ValueError):
    """Kullanıcı girdisi anlamca yanlış: worker 400 döner, mesaj CLI'da basılır."""


@dataclass(frozen=True)
class Query:
    steps: int
    seed: int


@dataclass
class Reconstruction:
    """`glb`: köşe renkli mesh · `ply`: gaussian splat · `pose`: nesnenin kamera sahnesindeki
    ölçeği, dönüşü (kuaterniyon) ve konumu."""

    glb: bytes
    ply: bytes
    faces: int
    vertices: int
    gaussians: int
    pose: dict[str, Any]
    info: dict[str, Any] = field(default_factory=dict)


class Reconstructor(Protocol):
    def reconstruct(self, rgba: Image.Image, query: Query) -> Reconstruction: ...


def _int(params: dict[str, Any], name: str, default: int, low: int, high: int) -> int:
    value = params.get(name, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise BadRequest(f"'{name}' tam sayı olmalı")
    if not low <= value <= high:
        raise BadRequest(f"'{name}' {low}–{high} aralığında olmalı (verilen: {value})")
    return value


def parse_query(params: dict[str, Any]) -> Query:
    """Hub tipleri doğruladı; burada aralıklar denetlenir (03 §2)."""
    return Query(
        steps=_int(params, "steps", 25, *STEPS_RANGE),
        seed=_int(params, "seed", 42, 0, SEED_MAX),
    )


def _open(data: bytes, what: str) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise BadRequest(f"{what} okunamadı: {exc}") from exc
    # sam3 maskeleri EXIF yönü uygulanmış görüntünün boyutunda: ikisi de aynı yönde açılır.
    return ImageOps.exif_transpose(image)


def load_image(data: bytes) -> Image.Image:
    """EXIF yönünü uygular; saydamlık varsa korur (RGBA), yoksa RGB."""
    image = _open(data, "görüntü")
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        return image.convert("RGBA")
    return image.convert("RGB")


def load_mask(data: bytes) -> np.ndarray:
    """Beyaz (ya da opak) = nesne. Alfa kanallı maskede alfa, yoksa parlaklık okunur."""
    mask = _open(data, "maske")
    if mask.mode in ("RGBA", "LA"):
        values = np.asarray(mask.getchannel("A"))
    else:
        values = np.asarray(mask.convert("L"))
    return values > MASK_THRESHOLD


def merge(image: Image.Image, mask: np.ndarray | None) -> tuple[Image.Image, str]:
    """Modele giden RGBA: maske alfa kanalına yazılır. Maske yoksa görüntünün kendi alfası.

    Döner: (RGBA görüntü, maskenin kaynağı: "mask" | "alpha").
    """
    if mask is not None:
        if mask.shape != (image.height, image.width):
            raise BadRequest(
                f"maske boyutu ({mask.shape[1]}x{mask.shape[0]}) görüntüyle "
                f"({image.width}x{image.height}) aynı olmalı"
            )
        alpha, source = mask, "mask"
    elif image.mode == "RGBA":
        alpha, source = np.asarray(image.getchannel("A")) > MASK_THRESHOLD, "alpha"
        if alpha.all():
            raise BadRequest("maske yok: --mask verin ya da arka planı saydam bir görüntü kullanın")
    else:
        raise BadRequest("maske yok: --mask verin ya da arka planı saydam bir görüntü kullanın")
    if alpha.sum() < MIN_MASK_PIXELS:
        raise BadRequest("maske boş ya da çok küçük: nesne en az birkaç yüz piksel olmalı")
    rgba = np.dstack([np.asarray(image.convert("RGB")), alpha.astype(np.uint8) * 255])
    return Image.fromarray(rgba, mode="RGBA"), source


def png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


OUTPUTS = ["result.json", "mesh.glb", "splat.ply", "input.png"]


def build_zip(
    rgba: Image.Image,
    filename: str | None,
    mask_source: str,
    query: Query,
    result: Reconstruction,
) -> bytes:
    """result.json + mesh.glb + splat.ply + input.png (modele giden, maskesi alfada girdi)."""
    body = {
        "outputs": OUTPUTS,
        "image": {"filename": filename, "width": rgba.width, "height": rgba.height},
        "mask_source": mask_source,
        "steps": query.steps,
        "seed": query.seed,
        "faces": result.faces,
        "vertices": result.vertices,
        "gaussians": result.gaussians,
        "pose": result.pose,
        **result.info,
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("result.json", json.dumps(body, ensure_ascii=False, indent=2))
        zf.writestr("mesh.glb", result.glb)
        zf.writestr("splat.ply", result.ply)
        zf.writestr("input.png", png(rgba))
    return buffer.getvalue()
