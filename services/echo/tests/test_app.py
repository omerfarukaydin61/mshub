import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from mshub_echo.app import create_app, parse_duration, safe_name


@pytest.fixture
def client():
    return TestClient(create_app(load_delay_s=0))


def unzip(content: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        return {n: zf.read(n) for n in zf.namelist()}


def test_healthz_loading_then_ready():
    loading = TestClient(create_app(load_delay_s=60))
    r = loading.get("/healthz")
    assert r.status_code == 503 and r.json()["status"] == "loading"
    assert loading.post("/api/infer", data={"params": "{}"}).status_code == 503
    assert TestClient(create_app(load_delay_s=0)).get("/healthz").json() == {"status": "ready"}


def test_infer_echoes_params_and_files(client):
    r = client.post(
        "/api/infer",
        data={"params": json.dumps({"msg": "merhaba"})},
        files={"file": ("x.txt", b"icerik", "text/plain")},
    )
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z = unzip(r.content)
    assert z["files/x.txt"] == b"icerik"
    result = json.loads(z["result.json"])
    assert result["params"] == {"msg": "merhaba"}
    assert result["outputs"] == ["result.json", "files/x.txt"]
    assert result["files"][0] == {
        "param": "file",
        "filename": "x.txt",
        "size": 6,
        "path": "files/x.txt",
    }


def test_infer_accepts_files_larger_than_starlette_default(client):
    big = b"0" * (3 * 1024 * 1024)
    r = client.post("/api/infer", data={"params": "{}"}, files={"file": ("big.bin", big)})
    assert r.status_code == 200
    assert len(unzip(r.content)["files/big.bin"]) == len(big)


def test_infer_same_filename_twice_does_not_collide(client):
    r = client.post(
        "/api/infer",
        data={"params": "{}"},
        files=[("a", ("same.txt", b"1")), ("b", ("same.txt", b"2"))],
    )
    z = unzip(r.content)
    assert z["files/same.txt"] == b"1" and z["files/b_same.txt"] == b"2"


@pytest.mark.parametrize(
    ("data", "fragment"),
    [
        ({}, "eksik"),
        ({"params": "not json"}, "geçerli JSON"),
        ({"params": "[1]"}, "nesnesi"),
        ({"params": json.dumps({"sleep": -1})}, "sleep"),
        ({"params": json.dumps({"sleep": True})}, "sleep"),
    ],
)
def test_infer_bad_input_is_400(client, data, fragment):
    r = client.post("/api/infer", data=data)
    assert r.status_code == 400 and fragment in r.json()["error"]


def test_infer_fail_is_500_and_worker_stays_usable(client):
    r = client.post("/api/infer", data={"params": json.dumps({"fail": True})})
    assert r.status_code == 500 and "fail=true" in r.json()["error"]
    assert client.post("/api/infer", data={"params": "{}"}).status_code == 200


def test_parse_duration_and_safe_name():
    assert parse_duration("2s") == 2 and parse_duration("1m") == 60 and parse_duration("0s") == 0
    with pytest.raises(ValueError):
        parse_duration("2 sn")
    assert safe_name("../../etc/passwd") == "passwd"
    assert safe_name("C:\\a\\b.png") == "b.png"
    assert safe_name("..") == "file"
