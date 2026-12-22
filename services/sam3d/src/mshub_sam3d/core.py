"""Request validation, image + mask merging and the result zip: torch-free, tested on the host.

The model layer (`model.py`) is a `Reconstructor`: it takes the RGBA image, with the object's
mask in the alpha channel, and the settings; it returns the mesh (GLB), the gaussian splat (PLY)
and the object's place in the scene. This module validates the settings, writes the mask into the
image and turns the outputs into the zip of 03 §2.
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
MASK_THRESHOLD = 127  # in a greyscale mask, values above this are the object
MIN_MASK_PIXELS = 64


class BadRequest(ValueError):
    """User input is semantically wrong: the worker returns 400, the CLI prints the message."""


@dataclass(frozen=True)
class Query:
    steps: int
    seed: int


@dataclass
class Reconstruction:
    """`glb`: vertex-coloured mesh · `ply`: gaussian splat · `pose`: scale, rotation (quaternion)
    and position of the object in the camera scene."""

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
        raise BadRequest(f"'{name}' must be an integer")
    if not low <= value <= high:
        raise BadRequest(f"'{name}' must be in the range {low}–{high} (given: {value})")
    return value


def parse_query(params: dict[str, Any]) -> Query:
    """The hub has validated the types; ranges are checked here (03 §2)."""
    return Query(
        steps=_int(params, "steps", 25, *STEPS_RANGE),
        seed=_int(params, "seed", 42, 0, SEED_MAX),
    )


def _open(data: bytes, what: str) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise BadRequest(f"cannot read {what}: {exc}") from exc
    # sam3 masks have the size of the EXIF-oriented image: both are opened in that orientation.
    return ImageOps.exif_transpose(image)


def load_image(data: bytes) -> Image.Image:
    """Applies the EXIF orientation; keeps transparency if present (RGBA), otherwise RGB."""
    image = _open(data, "image")
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        return image.convert("RGBA")
    return image.convert("RGB")


def load_mask(data: bytes) -> np.ndarray:
    """White (or opaque) = object. Reads alpha if the mask has it, otherwise luminance."""
    mask = _open(data, "mask")
    if mask.mode in ("RGBA", "LA"):
        values = np.asarray(mask.getchannel("A"))
    else:
        values = np.asarray(mask.convert("L"))
    return values > MASK_THRESHOLD


def merge(image: Image.Image, mask: np.ndarray | None) -> tuple[Image.Image, str]:
    """RGBA passed to the model: the mask goes into alpha; without one, the image's own alpha.

    Returns: (RGBA image, source of the mask: "mask" | "alpha").
    """
    if mask is not None:
        if mask.shape != (image.height, image.width):
            raise BadRequest(
                f"mask size ({mask.shape[1]}x{mask.shape[0]}) must equal the image size "
                f"({image.width}x{image.height})"
            )
        alpha, source = mask, "mask"
    elif image.mode == "RGBA":
        alpha, source = np.asarray(image.getchannel("A")) > MASK_THRESHOLD, "alpha"
        if alpha.all():
            raise BadRequest("no mask: give --mask or use an image with a transparent background")
    else:
        raise BadRequest("no mask: give --mask or use an image with a transparent background")
    if alpha.sum() < MIN_MASK_PIXELS:
        raise BadRequest("mask empty or too small: the object needs at least a few hundred pixels")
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
    """result.json + mesh.glb + splat.ply + input.png (model input, mask in alpha)."""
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
