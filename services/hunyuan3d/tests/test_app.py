import io
import json
import threading
import time
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from mshub_hunyuan3d.app import create_app
from mshub_hunyuan3d.core import Query, Shape, clear_faint_alpha


class FakeGenerator:
    """Returns fixed mesh bytes; records the settings and the background decision it receives."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[tuple[Query, bool, str]] = []

    def generate(self, image: Image.Image, query: Query, remove_bg: bool) -> Shape:
        self.calls.append((query, remove_bg, image.mode))
        if self.fail:
            raise RuntimeError("CUDA out of memory")
        return Shape(
            data=f"mesh-{query.format}".encode(),
            faces=12,
            vertices=8,
            image=image.convert("RGBA"),
            background_removed=remove_bg,
            info={"model": {"repo": "tencent/Hunyuan3D-2.1"}, "timings_ms": {"shape": 1}},
        )


def wait_ready(client: TestClient) -> None:
    for _ in range(200):
        if client.get("/healthz").status_code == 200:
            return
        time.sleep(0.01)
    raise AssertionError("model did not become ready")


@pytest.fixture
def fake():
    return FakeGenerator()


@pytest.fixture
def client(fake):
    with TestClient(create_app(lambda: fake)) as c:
        wait_ready(c)
        yield c


def jpeg(w: int = 40, h: int = 20, exif_orientation: int | None = None) -> bytes:
    img = Image.new("RGB", (w, h), (120, 130, 140))
    buf = io.BytesIO()
    if exif_orientation is None:
        img.save(buf, format="JPEG")
    else:
        exif = Image.Exif()
        exif[0x0112] = exif_orientation
        img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def rgba_png(transparent: bool) -> bytes:
    img = Image.new("RGBA", (32, 32), (200, 10, 10, 255))
    if transparent:
        img.putpixel((0, 0), (0, 0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def infer(client: TestClient, params: dict, image: bytes | None = None, name: str = "a.jpg"):
    files = {"image": (name, image if image is not None else jpeg(), "image/jpeg")}
    return client.post("/api/infer", data={"params": json.dumps(params)}, files=files)


def unzip(content: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        return {n: zf.read(n) for n in zf.namelist()}


def test_healthz_loading_then_ready():
    release = threading.Event()

    def slow_loader():
        release.wait(5)
        return FakeGenerator()

    with TestClient(create_app(slow_loader)) as c:
        r = c.get("/healthz")
        assert r.status_code == 503
        assert r.json()["status"] == "loading"
        assert infer(c, {}).status_code == 503
        release.set()
        wait_ready(c)
        assert c.get("/healthz").json() == {"status": "ready"}


def test_load_error_calls_handler():
    seen: list[BaseException] = []
    done = threading.Event()

    def broken():
        raise FileNotFoundError("model.fp16.ckpt missing")

    def on_error(exc: BaseException) -> None:
        seen.append(exc)
        done.set()

    with TestClient(create_app(broken, on_load_error=on_error)) as c:
        assert done.wait(5)
        assert c.get("/healthz").status_code == 503
    assert isinstance(seen[0], FileNotFoundError)


def test_defaults_produce_glb_zip(client, fake):
    r = infer(client, {}, name="mug.jpg")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
    files = unzip(r.content)
    assert set(files) == {"result.json", "mesh.glb", "input.png"}
    assert files["mesh.glb"] == b"mesh-glb"
    result = json.loads(files["result.json"])
    assert result["outputs"] == ["result.json", "mesh.glb", "input.png"]
    assert result["image"] == {"filename": "mug.jpg", "width": 40, "height": 20}
    assert (result["steps"], result["guidance"], result["octree_resolution"]) == (50, 7.5, 256)
    assert (result["seed"], result["format"], result["texture"]) == (1234, "glb", False)
    assert (result["faces"], result["vertices"]) == (12, 8)
    assert result["model"] == {"repo": "tencent/Hunyuan3D-2.1"}
    assert Image.open(io.BytesIO(files["input.png"])).mode == "RGBA"


def test_params_reach_generator(client, fake):
    params = {"steps": 30, "guidance": 5, "octree_resolution": 384, "seed": 7, "format": "obj"}
    r = infer(client, params)
    assert r.status_code == 200
    query, _, _ = fake.calls[0]
    assert query == Query(
        remove_bg=True,
        steps=30,
        guidance=5.0,
        octree_resolution=384,
        seed=7,
        format="obj",
        texture=False,
    )
    files = unzip(r.content)
    assert files["mesh.obj"] == b"mesh-obj"
    assert "mesh.glb" not in files


def test_texture_reaches_generator(client, fake):
    r = infer(client, {"texture": True})
    assert r.status_code == 200
    query, _, _ = fake.calls[0]
    assert query.texture is True
    assert json.loads(unzip(r.content)["result.json"])["texture"] is True


def test_opaque_image_background_removed(client, fake):
    r = infer(client, {}, image=rgba_png(transparent=False), name="a.png")
    assert r.status_code == 200
    _, remove_bg, mode = fake.calls[0]
    assert remove_bg is True
    assert mode == "RGBA"
    assert json.loads(unzip(r.content)["result.json"])["background_removed"] is True


def test_transparent_image_keeps_its_background(client, fake):
    r = infer(client, {}, image=rgba_png(transparent=True), name="a.png")
    assert r.status_code == 200
    _, remove_bg, _ = fake.calls[0]
    assert remove_bg is False
    result = json.loads(unzip(r.content)["result.json"])
    assert (result["remove_bg"], result["background_removed"]) == (True, False)


def test_clear_faint_alpha_zeroes_only_near_invisible_pixels():
    image = Image.new("RGBA", (4, 1), (200, 100, 50, 0))
    for x, a in enumerate((3, 8, 9, 255)):
        image.putpixel((x, 0), (200, 100, 50, a))
    cleared = clear_faint_alpha(image)
    assert [cleared.getpixel((x, 0))[3] for x in range(4)] == [0, 0, 9, 255]
    assert cleared.getpixel((3, 0)) == (200, 100, 50, 255)
    assert image.getpixel((0, 0))[3] == 3  # the input is unchanged


def test_remove_bg_false_skips_removal(client, fake):
    assert infer(client, {"remove_bg": False}).status_code == 200
    assert fake.calls[0][1] is False


def test_exif_orientation_applied(client, fake):
    r = infer(client, {}, image=jpeg(40, 20, exif_orientation=6))
    assert r.status_code == 200
    result = json.loads(unzip(r.content)["result.json"])
    assert result["image"]["width"] == 20 and result["image"]["height"] == 40


@pytest.mark.parametrize(
    ("params", "fragment"),
    [
        ({"steps": 0}, "'steps' must be in the range 1–100"),
        ({"steps": 101}, "'steps' must be in the range 1–100"),
        ({"steps": 2.5}, "'steps' must be an integer"),
        ({"steps": True}, "'steps' must be an integer"),
        ({"octree_resolution": 32}, "'octree_resolution' must be in the range 64–512"),
        ({"guidance": 25}, "'guidance' must be in the range 0–20"),
        ({"guidance": "x"}, "'guidance' must be a number"),
        ({"seed": -1}, "'seed'"),
        ({"format": "stl"}, "'format'"),
        ({"remove_bg": "yes"}, "'remove_bg'"),
        ({"texture": "yes"}, "'texture'"),
        ({"texture": True, "format": "obj"}, "--format glb"),
    ],
)
def test_bad_params_400(client, fake, params, fragment):
    r = infer(client, params)
    assert r.status_code == 400
    assert fragment in r.json()["error"]
    assert fake.calls == []


def test_unreadable_image_400(client):
    r = infer(client, {}, image=b"not an image")
    assert r.status_code == 400
    assert "cannot read image" in r.json()["error"]


def test_missing_parts_400(client):
    r = client.post("/api/infer", data={"params": "{}"})
    assert r.status_code == 400 and "--image" in r.json()["error"]
    files = {"image": ("a.jpg", jpeg(), "image/jpeg")}
    r = client.post("/api/infer", files=files)
    assert r.status_code == 400 and "'params'" in r.json()["error"]
    r = client.post("/api/infer", data={"params": "[1]"}, files=files)
    assert r.status_code == 400 and "JSON object" in r.json()["error"]


def test_generator_failure_500_and_worker_stays_up():
    failing = FakeGenerator(fail=True)
    with TestClient(create_app(lambda: failing)) as c:
        wait_ready(c)
        r = infer(c, {})
        assert r.status_code == 500
        assert "CUDA out of memory" in r.json()["error"]
        assert c.get("/healthz").status_code == 200


def test_busy_returns_409():
    entered, release = threading.Event(), threading.Event()

    class Slow(FakeGenerator):
        def generate(self, image, query, remove_bg):
            entered.set()
            release.wait(5)
            return super().generate(image, query, remove_bg)

    with TestClient(create_app(lambda: Slow())) as c:
        wait_ready(c)
        results: list[int] = []
        worker = threading.Thread(target=lambda: results.append(infer(c, {}).status_code))
        worker.start()
        assert entered.wait(5)
        assert infer(c, {}).status_code == 409
        release.set()
        worker.join(5)
        assert results == [200]
