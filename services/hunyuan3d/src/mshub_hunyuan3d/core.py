"""İstek doğrulama ve sonuç zip'i: torch'suz (Pillow), host'ta test edilir.

Model katmanı (`model.py`) bir `ShapeGenerator`'dır: görüntüyü ve ayarları alır, seçilen
biçimde dışa aktarılmış mesh'i döner. Burası ayarları doğrular, arka planın silinip
silinmeyeceğine karar verir ve çıktıları 03 §2'deki zip'e dönüştürür.
"""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass, field
from typing import Any, Protocol

from PIL import Image, ImageOps, UnidentifiedImageError

FORMATS = ("glb", "obj")
STEPS_RANGE = (1, 100)
GUIDANCE_RANGE = (0.0, 20.0)
OCTREE_RANGE = (64, 512)
SEED_MAX = 2**32 - 1
FAINT_ALPHA = 8  # bu ve altı (0-255) arka plan sayılır


class BadRequest(ValueError):
    """Kullanıcı girdisi anlamca yanlış: worker 400 döner, mesaj CLI'da basılır."""


@dataclass(frozen=True)
class Query:
    remove_bg: bool
    steps: int
    guidance: float
    octree_resolution: int
    seed: int
    format: str
    texture: bool


@dataclass
class Shape:
    """`data`: `format` biçiminde dışa aktarılmış mesh · `image`: modele giden RGBA girdi."""

    data: bytes
    faces: int
    vertices: int
    image: Image.Image
    background_removed: bool
    info: dict[str, Any] = field(default_factory=dict)


class ShapeGenerator(Protocol):
    def generate(self, image: Image.Image, query: Query, remove_bg: bool) -> Shape: ...


def _int(params: dict[str, Any], name: str, default: int, low: int, high: int) -> int:
    value = params.get(name, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise BadRequest(f"'{name}' tam sayı olmalı")
    if not low <= value <= high:
        raise BadRequest(f"'{name}' {low}–{high} aralığında olmalı (verilen: {value})")
    return value


def parse_query(params: dict[str, Any]) -> Query:
    """Hub tipleri doğruladı; burada anlam ve aralıklar denetlenir (03 §2)."""
    remove_bg = params.get("remove_bg", True)
    if not isinstance(remove_bg, bool):
        raise BadRequest("'remove_bg' true/false olmalı")
    guidance = params.get("guidance", 7.5)
    if isinstance(guidance, bool) or not isinstance(guidance, (int, float)):
        raise BadRequest("'guidance' sayı olmalı")
    if not GUIDANCE_RANGE[0] <= guidance <= GUIDANCE_RANGE[1]:
        low, high = GUIDANCE_RANGE
        raise BadRequest(f"'guidance' {low:g}–{high:g} aralığında olmalı (verilen: {guidance})")
    fmt = params.get("format", "glb")
    if fmt not in FORMATS:
        raise BadRequest(f"'format' şunlardan biri olmalı: {', '.join(FORMATS)}")
    texture = params.get("texture", False)
    if not isinstance(texture, bool):
        raise BadRequest("'texture' true/false olmalı")
    if texture and fmt != "glb":
        raise BadRequest("doku yalnız GLB'ye gömülür: --texture ile --format glb kullanın")
    return Query(
        remove_bg=remove_bg,
        steps=_int(params, "steps", 50, *STEPS_RANGE),
        guidance=float(guidance),
        octree_resolution=_int(params, "octree_resolution", 256, *OCTREE_RANGE),
        seed=_int(params, "seed", 1234, 0, SEED_MAX),
        format=fmt,
        texture=texture,
    )


def load_image(data: bytes) -> Image.Image:
    """EXIF yönünü uygular; saydamlığı korur (RGBA), diğer kipleri RGB'ye çevirir."""
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise BadRequest(f"görüntü okunamadı: {exc}") from exc
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        return image.convert("RGBA")
    return image.convert("RGB")


def has_transparency(image: Image.Image) -> bool:
    """Arka planı zaten silinmiş mi: alfa kanalı var ve en az bir piksel saydam."""
    if image.mode != "RGBA":
        return False
    low, _ = image.getchannel("A").getextrema()
    return low < 255


def should_remove_bg(image: Image.Image, query: Query) -> bool:
    """`remove_bg` açıkken, görüntü zaten saydam arka planlıysa silme atlanır."""
    return query.remove_bg and not has_transparency(image)


def clear_faint_alpha(image: Image.Image) -> Image.Image:
    """rembg'nin yumuşak maskesi arka planda neredeyse görünmez alfa bırakır; hy3dshape bunu
    nesne sayıp altına zemin plakası üretir (canlı ölçüm, Faz 6). O pikseller tam saydam olur."""
    alpha = image.getchannel("A").point(lambda a: 0 if a <= FAINT_ALPHA else a)
    cleared = image.copy()
    cleared.putalpha(alpha)
    return cleared


def png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def build_zip(image: Image.Image, filename: str | None, query: Query, shape: Shape) -> bytes:
    """result.json + mesh.<format> + input.png (modele giden, arka planı silinmiş girdi)."""
    mesh_path = f"mesh.{query.format}"
    outputs = ["result.json", mesh_path, "input.png"]
    width, height = image.size
    result = {
        "outputs": outputs,
        "image": {"filename": filename, "width": width, "height": height},
        "remove_bg": query.remove_bg,
        "background_removed": shape.background_removed,
        "steps": query.steps,
        "guidance": query.guidance,
        "octree_resolution": query.octree_resolution,
        "seed": query.seed,
        "format": query.format,
        "texture": query.texture,
        "faces": shape.faces,
        "vertices": shape.vertices,
        **shape.info,
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("result.json", json.dumps(result, ensure_ascii=False, indent=2))
        zf.writestr(mesh_path, shape.data)
        zf.writestr("input.png", png(shape.image))
    return buffer.getvalue()
