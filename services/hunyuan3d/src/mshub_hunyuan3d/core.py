"""Request validation and the result zip: torch-free (Pillow), tested on the host.

The model layer (`model.py`) is a `ShapeGenerator`: it takes the image and the settings and
returns the mesh exported in the chosen format. This module validates the settings, decides
whether the background is removed, and turns the outputs into the zip of 03 §2.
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
FAINT_ALPHA = 8  # this and below (0-255) counts as background


class BadRequest(ValueError):
    """User input is semantically wrong: the worker returns 400, the CLI prints the message."""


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
    """`data`: mesh exported as `format` · `image`: RGBA input passed to the model."""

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
        raise BadRequest(f"'{name}' must be an integer")
    if not low <= value <= high:
        raise BadRequest(f"'{name}' must be in the range {low}–{high} (given: {value})")
    return value


def parse_query(params: dict[str, Any]) -> Query:
    """The hub has validated the types; meaning and ranges are checked here (03 §2)."""
    remove_bg = params.get("remove_bg", True)
    if not isinstance(remove_bg, bool):
        raise BadRequest("'remove_bg' must be true/false")
    guidance = params.get("guidance", 7.5)
    if isinstance(guidance, bool) or not isinstance(guidance, (int, float)):
        raise BadRequest("'guidance' must be a number")
    if not GUIDANCE_RANGE[0] <= guidance <= GUIDANCE_RANGE[1]:
        low, high = GUIDANCE_RANGE
        raise BadRequest(f"'guidance' must be in the range {low:g}–{high:g} (given: {guidance})")
    fmt = params.get("format", "glb")
    if fmt not in FORMATS:
        raise BadRequest(f"'format' must be one of: {', '.join(FORMATS)}")
    texture = params.get("texture", False)
    if not isinstance(texture, bool):
        raise BadRequest("'texture' must be true/false")
    if texture and fmt != "glb":
        raise BadRequest("a texture can only be embedded in a GLB: use --format glb with --texture")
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
    """Applies the EXIF orientation; keeps transparency (RGBA), converts other modes to RGB."""
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise BadRequest(f"cannot read image: {exc}") from exc
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        return image.convert("RGBA")
    return image.convert("RGB")


def has_transparency(image: Image.Image) -> bool:
    """Is the background already removed: has alpha and at least one transparent pixel."""
    if image.mode != "RGBA":
        return False
    low, _ = image.getchannel("A").getextrema()
    return low < 255


def should_remove_bg(image: Image.Image, query: Query) -> bool:
    """With `remove_bg` on, removal is skipped if the image already has a transparent background."""
    return query.remove_bg and not has_transparency(image)


def clear_faint_alpha(image: Image.Image) -> Image.Image:
    """rembg's soft mask leaves almost invisible alpha in the background; hy3dshape takes it for
    part of the object and generates a ground plate under it (live measurement, Phase 6).
    Those pixels become fully transparent."""
    alpha = image.getchannel("A").point(lambda a: 0 if a <= FAINT_ALPHA else a)
    cleared = image.copy()
    cleared.putalpha(alpha)
    return cleared


def png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def build_zip(image: Image.Image, filename: str | None, query: Query, shape: Shape) -> bytes:
    """result.json + mesh.<format> + input.png (input passed to the model, background removed)."""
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
