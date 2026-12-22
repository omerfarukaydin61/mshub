import io
import json
import time
import zipfile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from mshub_sam3d.app import create_app
from mshub_sam3d.core import Query, Reconstruction


class FakeReconstructor:
    """Returns fixed outputs; records the RGBA input and the settings it receives."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[tuple[Image.Image, Query]] = []

    def reconstruct(self, rgba: Image.Image, query: Query) -> Reconstruction:
        self.calls.append((rgba, query))
        if self.fail:
            raise RuntimeError("CUDA out of memory")
        return Reconstruction(
            glb=b"glb-bytes",
            ply=b"ply-bytes",
            faces=12,
            vertices=8,
            gaussians=100,
            pose={"translation": [0.0, 0.1, 2.0], "rotation": [1.0, 0, 0, 0], "scale": [0.5]},
            info={"model": {"repo": "facebook/sam-3d-objects"}, "timings_ms": {"generate": 1}},
        )


def wait_ready(client: TestClient) -> None:
    for _ in range(200):
        if client.get("/healthz").status_code == 200:
            return
        time.sleep(0.01)
    raise AssertionError("model did not become ready")


@pytest.fixture
def fake():
    return FakeReconstructor()


@pytest.fixture
def client(fake):
    with TestClient(create_app(lambda: fake)) as c:
        wait_ready(c)
        yield c


def encode(img: Image.Image, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def photo(w: int = 64, h: int = 48) -> bytes:
    return encode(Image.new("RGB", (w, h), (120, 130, 140)), "JPEG")


def mask_png(w: int = 64, h: int = 48, box=(16, 12, 48, 36), mode: str = "L") -> bytes:
    values = np.zeros((h, w), dtype=np.uint8)
    x1, y1, x2, y2 = box
    values[y1:y2, x1:x2] = 255
    img = Image.fromarray(values, mode="L")
    if mode == "RGBA":  # mask with alpha channel: colour black, object opaque
        rgba = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        rgba.putalpha(img)
        img = rgba
    return encode(img)


def cutout(w: int = 64, h: int = 48) -> bytes:
    """An opaque square on transparent ground: its mask is its own alpha."""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    img.paste((200, 50, 50, 255), (16, 12, 48, 36))
    return encode(img)


def post(client: TestClient, image: bytes, mask: bytes | None = None, **params):
    files = {"image": ("room.jpg", image)}
    if mask is not None:
        files["mask"] = ("0.png", mask)
    return client.post("/api/infer", data={"params": json.dumps(params)}, files=files)


def unzip(body: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(body)) as zf:
        return {name: zf.read(name) for name in zf.namelist()}


def test_healthz_loading_then_ready():
    gate: list[FakeReconstructor] = []

    def loader():
        while not gate:
            time.sleep(0.01)
        return gate[0]

    with TestClient(create_app(loader)) as c:
        r = c.get("/healthz")
        assert r.status_code == 503 and r.json()["status"] == "loading"
        gate.append(FakeReconstructor())
        wait_ready(c)


def test_load_error_calls_handler():
    seen: list[BaseException] = []

    def loader():
        raise FileNotFoundError("pipeline.yaml missing")

    with TestClient(create_app(loader, on_load_error=seen.append)) as c:
        for _ in range(200):
            if seen:
                break
            time.sleep(0.01)
        assert isinstance(seen[0], FileNotFoundError)
        assert c.get("/healthz").status_code == 503


def test_mask_goes_into_alpha(client, fake):
    r = post(client, photo(), mask_png())
    assert r.status_code == 200
    rgba, query = fake.calls[0]
    assert rgba.mode == "RGBA" and rgba.size == (64, 48)
    alpha = np.asarray(rgba.getchannel("A"))
    assert alpha[20, 30] == 255 and alpha[0, 0] == 0
    assert alpha.sum() == 32 * 24 * 255
    assert query == Query(steps=25, seed=42)


def test_rgba_mask_uses_alpha_channel(client, fake):
    assert post(client, photo(), mask_png(mode="RGBA")).status_code == 200
    alpha = np.asarray(fake.calls[0][0].getchannel("A"))
    assert alpha[20, 30] == 255 and alpha[0, 0] == 0


def test_transparent_image_without_mask(client, fake):
    r = post(client, cutout())
    assert r.status_code == 200
    files = unzip(r.content)
    assert json.loads(files["result.json"])["mask_source"] == "alpha"
    rgb = np.asarray(fake.calls[0][0].convert("RGB"))
    assert tuple(rgb[20, 30]) == (200, 50, 50)


def test_mask_overrides_image_alpha(client, fake):
    r = post(client, cutout(), mask_png(box=(0, 0, 10, 10)))
    assert r.status_code == 200
    alpha = np.asarray(fake.calls[0][0].getchannel("A"))
    assert alpha[5, 5] == 255 and alpha[20, 30] == 0


@pytest.mark.parametrize(
    "image, mask, message",
    [
        (photo(), None, "no mask"),
        (encode(Image.new("RGBA", (64, 48), (9, 9, 9, 255))), None, "no mask"),
        (photo(), mask_png(w=32), "must equal the image size"),
        (photo(), mask_png(box=(0, 0, 2, 2)), "too small"),
        (photo(), b"not-an-image", "cannot read mask"),
        (b"not-an-image", None, "cannot read image"),
    ],
)
def test_bad_inputs(client, fake, image, mask, message):
    r = post(client, image, mask)
    assert r.status_code == 400
    assert message in r.json()["error"]
    assert fake.calls == []


@pytest.mark.parametrize(
    "params, message",
    [
        ({"steps": 0}, "'steps' must be in the range 1–50"),
        ({"steps": 51}, "'steps' must be in the range 1–50"),
        ({"steps": "10"}, "'steps' must be an integer"),
        ({"seed": -1}, "'seed'"),
        ({"seed": True}, "'seed' must be an integer"),
    ],
)
def test_param_ranges(client, params, message):
    r = post(client, photo(), mask_png(), **params)
    assert r.status_code == 400
    assert message in r.json()["error"]


def test_zip_contents(client):
    r = post(client, photo(), mask_png(), steps=12, seed=7)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
    files = unzip(r.content)
    assert sorted(files) == ["input.png", "mesh.glb", "result.json", "splat.ply"]
    assert files["mesh.glb"] == b"glb-bytes" and files["splat.ply"] == b"ply-bytes"
    result = json.loads(files["result.json"])
    assert result["outputs"] == ["result.json", "mesh.glb", "splat.ply", "input.png"]
    assert result["image"] == {"filename": "room.jpg", "width": 64, "height": 48}
    assert result["mask_source"] == "mask"
    assert (result["steps"], result["seed"]) == (12, 7)
    assert (result["faces"], result["vertices"], result["gaussians"]) == (12, 8, 100)
    assert result["pose"]["scale"] == [0.5]
    assert result["model"]["repo"] == "facebook/sam-3d-objects"
    assert Image.open(io.BytesIO(files["input.png"])).mode == "RGBA"


def test_exif_orientation_matches_mask(client, fake):
    """sam3 masks have the EXIF-oriented size: the 64x48 image is stored rotated by 90°."""
    img = Image.new("RGB", (48, 64), (1, 2, 3))
    exif = img.getexif()
    exif[0x0112] = 6  # show rotated 90° clockwise
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    r = post(client, buf.getvalue(), mask_png(w=64, h=48))
    assert r.status_code == 200
    assert fake.calls[0][0].size == (64, 48)


def test_missing_params_and_image(client):
    r = client.post("/api/infer", files={"image": ("a.jpg", photo())})
    assert r.status_code == 400 and "'params'" in r.json()["error"]
    r = client.post("/api/infer", data={"params": "{}"})
    assert r.status_code == 400 and "--image" in r.json()["error"]
    r = client.post("/api/infer", data={"params": "[1]"}, files={"image": ("a.jpg", photo())})
    assert r.status_code == 400 and "JSON object" in r.json()["error"]


def test_model_failure_is_500_and_worker_survives():
    fake = FakeReconstructor(fail=True)
    with TestClient(create_app(lambda: fake)) as c:
        wait_ready(c)
        r = post(c, photo(), mask_png())
        assert r.status_code == 500
        assert "CUDA out of memory" in r.json()["error"]
        assert c.get("/healthz").status_code == 200
