import io
import json
import threading
import time
import zipfile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from mshub_sam3.app import create_app
from mshub_sam3.core import Query, Segmentation, normalized_cxcywh


class FakeSegmenter:
    """Returns two rectangular instances; scores ascend on purpose (the output must descend)."""

    def __init__(self, count: int = 2, fail: bool = False) -> None:
        self.count, self.fail = count, fail
        self.queries: list[Query] = []

    def segment(self, image: Image.Image, query: Query) -> Segmentation:
        self.queries.append(query)
        if self.fail:
            raise RuntimeError("CUDA out of memory")
        w, h = image.size
        masks = np.zeros((self.count, h, w), dtype=bool)
        boxes = np.zeros((self.count, 4), dtype=np.float32)
        for i in range(self.count):
            x1, y1, x2, y2 = 2 + i * 10, 3, 8 + i * 10, 9
            masks[i, y1:y2, x1:x2] = True
            boxes[i] = (x1, y1, x2, y2)
        scores = np.linspace(0.6, 0.9, self.count, dtype=np.float32)
        return Segmentation(masks, boxes, scores, {"model": {"repo": "facebook/sam3.1"}})


def wait_ready(client: TestClient) -> None:
    for _ in range(200):
        if client.get("/healthz").status_code == 200:
            return
        time.sleep(0.01)
    raise AssertionError("model did not become ready")


@pytest.fixture
def fake():
    return FakeSegmenter()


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


def infer(client: TestClient, params: dict, image: bytes | None = None, name: str = "a.jpg"):
    files = {"image": (name, image if image is not None else jpeg(), "image/jpeg")}
    return client.post("/api/infer", data={"params": json.dumps(params)}, files=files)


def unzip(content: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        return {n: zf.read(n) for n in zf.namelist()}


def test_healthz_loading_then_ready():
    release = threading.Event()
    seg = FakeSegmenter()

    def slow_loader():
        release.wait(5)
        return seg

    with TestClient(create_app(slow_loader)) as c:
        r = c.get("/healthz")
        assert r.status_code == 503 and r.json()["status"] == "loading"
        assert infer(c, {"prompt": "car"}).status_code == 503
        release.set()
        wait_ready(c)
        assert c.get("/healthz").json() == {"status": "ready"}


def test_load_error_goes_to_handler():
    seen: list[BaseException] = []
    done = threading.Event()

    def broken():
        raise RuntimeError("checkpoint does not match the image model")

    def handler(exc):
        seen.append(exc)
        done.set()

    with TestClient(create_app(broken, on_load_error=handler)) as c:
        assert done.wait(5)
        assert c.get("/healthz").status_code == 503
    assert "does not match" in str(seen[0])


def test_text_prompt_zip_layout_and_order(client, fake):
    r = infer(client, {"prompt": "  car  ", "threshold": 0.5})
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z = unzip(r.content)
    assert set(z) == {"result.json", "overlay.png", "masks/0.png", "masks/1.png"}
    result = json.loads(z["result.json"])
    assert result["outputs"] == ["result.json", "overlay.png", "masks/0.png", "masks/1.png"]
    assert result["prompt"] == "car" and fake.queries[0].prompt == "car"
    assert result["image"] == {"filename": "a.jpg", "width": 40, "height": 20}
    assert result["count"] == 2 and result["model"] == {"repo": "facebook/sam3.1"}
    first, second = result["instances"]
    assert first["score"] == pytest.approx(0.9) and second["score"] == pytest.approx(0.6)
    assert first == {
        "id": 0,
        "score": first["score"],
        "box": [12.0, 3.0, 18.0, 9.0],
        "area": 36,
        "mask": "masks/0.png",
    }

    mask = Image.open(io.BytesIO(z["masks/0.png"]))
    assert mask.mode == "L" and mask.size == (40, 20)
    arr = np.asarray(mask)
    assert set(np.unique(arr)) == {0, 255} and (arr == 255).sum() == 36
    assert arr[3:9, 12:18].all()

    over = Image.open(io.BytesIO(z["overlay.png"]))
    assert over.size == (40, 20) and over.mode == "RGB"


def test_no_instances_still_returns_result_and_overlay(fake, client):
    fake.count = 0
    z = unzip(infer(client, {"prompt": "unicorn"}).content)
    assert set(z) == {"result.json", "overlay.png"}
    result = json.loads(z["result.json"])
    assert result["count"] == 0 and result["instances"] == []


def test_boxes_are_split_and_clipped(client, fake):
    r = infer(client, {"box": [-10, 5, 30, 500, 1, 1, 4, 4], "exclude": [20, 2, 25, 6]})
    assert r.status_code == 200
    q = fake.queries[0]
    assert q.prompt is None
    assert q.boxes == [(0.0, 5.0, 30.0, 20.0), (1.0, 1.0, 4.0, 4.0)]
    assert q.exclude == [(20.0, 2.0, 25.0, 6.0)]
    assert json.loads(unzip(r.content)["result.json"])["box"][0] == [0.0, 5.0, 30.0, 20.0]


def test_exif_orientation_is_applied(client):
    # Orientation 6: the image is shown rotated by 90° → width and height swap.
    r = infer(client, {"prompt": "car"}, image=jpeg(40, 20, exif_orientation=6))
    result = json.loads(unzip(r.content)["result.json"])
    assert (result["image"]["width"], result["image"]["height"]) == (20, 40)


@pytest.mark.parametrize(
    ("params", "needle"),
    [
        ({}, "no prompt"),
        ({"prompt": "   "}, "no prompt"),
        ({"exclude": [1, 1, 5, 5]}, "no prompt"),
        ({"box": [1, 2, 3, 4, 5]}, "multiple of 4"),
        ({"box": [10, 2, 5, 8]}, "x2 > x1"),
        ({"box": [100, 100, 200, 200]}, "outside the image (40x20)"),
        ({"box": ["a", 1, 2, 3]}, "list of numbers"),
        ({"prompt": "car", "threshold": 1.5}, "between 0 and 1"),
        ({"prompt": 3}, "must be text"),
    ],
)
def test_bad_params_are_400(client, fake, params, needle):
    r = infer(client, params)
    assert r.status_code == 400 and needle in r.json()["error"]
    assert fake.queries == []


def test_bad_requests_are_400(client):
    assert "missing" in client.post("/api/infer", data={"params": "{}"}).json()["error"]
    r = client.post("/api/infer", data={"params": "{x"}, files={"image": ("a.jpg", jpeg())})
    assert r.status_code == 400 and "JSON" in r.json()["error"]
    r = infer(client, {"prompt": "car"}, image=b"not an image", name="a.txt")
    assert r.status_code == 400 and "cannot read image" in r.json()["error"]
    r = client.post("/api/infer", data={"params": json.dumps({"prompt": "car"})})
    assert r.status_code == 400 and "--image" in r.json()["error"]


def test_model_failure_is_500_and_worker_stays_up():
    seg = FakeSegmenter(fail=True)
    with TestClient(create_app(lambda: seg)) as c:
        wait_ready(c)
        r = infer(c, {"prompt": "car"})
        assert r.status_code == 500 and "CUDA out of memory" in r.json()["error"]
        assert c.get("/healthz").status_code == 200


def test_large_image_part_is_accepted(client):
    big = Image.fromarray(np.random.default_rng(0).integers(0, 255, (1200, 1600, 3), np.uint8))
    buf = io.BytesIO()
    big.save(buf, format="PNG")
    assert len(buf.getvalue()) > 1024 * 1024
    r = infer(client, {"prompt": "car"}, image=buf.getvalue(), name="big.png")
    assert r.status_code == 200


def test_normalized_cxcywh():
    assert normalized_cxcywh((10, 20, 30, 60), 100, 200) == [0.2, 0.2, 0.2, 0.2]
