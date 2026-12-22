"""Fake Docker layer, fake workers and a temporary entry tree for the unit tests."""

from __future__ import annotations

import asyncio
import io
import json
import textwrap
import time
import zipfile
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient

from mshub_hub.app import create_app
from mshub_hub.config import Settings
from mshub_hub.docker_backend import BuildError, ContainerInfo, RunSpec

MANIFESTS = {
    "echo": """
        kind: model
        port: 8000
        params:
          - {name: msg, type: string, default: "hello"}
          - {name: file, type: file}
          - {name: sleep, type: float, default: 0}
          - {name: fail, type: bool, default: false}
          - {name: crash, type: bool, default: false}
        """,
    "big-a": "kind: model\nport: 8000\ngpu: true\nvram_gb: 10\n",
    "big-b": "kind: model\nport: 8000\ngpu: true\nvram_gb: 10\n",
    "gui": """
        kind: app
        port: 8188
        gpu: true
        vram_gb: 8
        ui: {host_port: 18188, path: /ui}
        mounts:
          - {volume: mshub-gui-venv, target: /venv}
        """,
    "weighted": """
        kind: model
        port: 8000
        weights:
          - {repo: acme/missing-model}
          - {repo: acme/present-model}
        """,
    "mounted": """
        kind: model
        port: 8000
        mounts:
          - {name: thing, target: /thing, mode: ro}
        """,
    "slow": "kind: model\nport: 8000\nstartup_timeout: 1s\n",
    "broken": "kind: model\nport: not-a-port\n",
}


def write_tree(root: Path) -> None:
    for name, body in MANIFESTS.items():
        directory = root / "src" / "services" / name
        directory.mkdir(parents=True)
        header = f"name: {name}\nversion: 0.1.0\ntitle: {name}\nsummary: test entry {name}\n"
        (directory / "mshub.yaml").write_text(
            header + textwrap.dedent(body).lstrip(), encoding="utf-8"
        )
    snapshot = root / "hf" / "models--acme--present-model" / "snapshots" / "abc123"
    snapshot.mkdir(parents=True)
    (snapshot / "model.safetensors").write_bytes(b"x")


class FakeBackend:
    """In-memory imitation of Docker: images, containers, volumes."""

    def __init__(self) -> None:
        self.tags: set[str] = set()
        self.containers: dict[str, dict] = {}
        self.volumes: set[str] = {"mshub-gui-venv"}
        self.builds: list[str] = []
        self.runs: list[RunSpec] = []
        self.fail_build: set[str] = set()

    def images(self) -> set[str]:
        return set(self.tags)

    def image_exists(self, tag: str) -> bool:
        return tag in self.tags

    def build(self, context, tag, entry, on_line) -> None:
        assert (context / "mshub.yaml").is_file()
        self.builds.append(tag)
        on_line(f"#1 building {tag}")
        if entry in self.fail_build:
            raise BuildError("ERROR: failed to solve")
        self.tags.add(tag)

    def remove_other_images(self, entry: str, keep_tag: str) -> None:
        pass

    def run(self, spec: RunSpec) -> None:
        assert spec.name not in self.containers, "the old container must be removed first"
        self.runs.append(spec)
        self.containers[spec.name] = {"status": "running", "labels": dict(spec.labels)}

    def remove_container(self, name: str) -> None:
        self.containers.pop(name, None)

    def status(self, name: str) -> str | None:
        container = self.containers.get(name)
        return None if container is None else container["status"]

    def managed(self) -> list[ContainerInfo]:
        return [ContainerInfo(n, c["status"], c["labels"]) for n, c in self.containers.items()]

    def logs(self, name: str, tail: int) -> str | None:
        return f"{name} log line\n" if name in self.containers else None

    def follow_logs(self, name: str, tail: int) -> Iterator[bytes] | None:
        if name not in self.containers:
            return None
        return iter([f"{name} log line\n".encode(), b"new line\n"])

    def remove_volume(self, name: str) -> bool:
        if name in self.volumes:
            self.volumes.remove(name)
            return True
        return False


def make_zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buffer.getvalue()


class FakeWorkers:
    """Answers HTTP requests sent to a container name (httpx2 MockTransport handler)."""

    def __init__(self, backend: FakeBackend) -> None:
        self.backend = backend
        self.unhealthy_polls: dict[str, int] = defaultdict(int)  # number of polls that return 503
        self.health_calls: dict[str, int] = defaultdict(int)
        self.requests: list[bytes] = []

    async def __call__(self, request: httpx2.Request) -> httpx2.Response:
        host = request.url.host
        container = self.backend.containers.get(host)
        if container is None or container["status"] != "running":
            raise httpx2.ConnectError(f"{host} not found", request=request)
        if request.method == "GET":
            self.health_calls[host] += 1
            if self.health_calls[host] <= self.unhealthy_polls[host]:
                return httpx2.Response(503, json={"status": "loading"})
            return httpx2.Response(200, json={"status": "ready"})
        body = request.content
        self.requests.append(body)
        params = json.loads(body.split(b'name="params"\r\n\r\n', 1)[1].split(b"\r\n--", 1)[0])
        if params.get("sleep"):
            await asyncio.sleep(params["sleep"])
        if params.get("crash"):
            container["status"] = "exited"
            raise httpx2.RemoteProtocolError("connection lost", request=request)
        if params.get("fail"):
            return httpx2.Response(500, json={"error": "requested error"})
        if params.get("msg") == "bad":
            return httpx2.Response(400, json={"error": "meaningless message"})
        result = {"outputs": ["result.json"], "params": params}
        return httpx2.Response(
            200,
            content=make_zip({"result.json": json.dumps(result).encode()}),
            headers={"content-type": "application/zip"},
        )


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    write_tree(tmp_path)
    return tmp_path


@pytest.fixture
def backend() -> FakeBackend:
    return FakeBackend()


@pytest.fixture
def workers(backend: FakeBackend) -> FakeWorkers:
    return FakeWorkers(backend)


def make_settings(root: Path, **overrides) -> Settings:
    values = {
        "port": 7700,
        "jobs_dir": root / "jobs",
        "src_dir": root / "src",
        "hf_cache_dir": root / "hf",
        "job_retention_s": 3600,
        "vram_budget_gb": 15,
        "reap_interval_s": 3600,  # tests call the reaper by hand
        "network": "mshub-test",
        "mounts": {"MSHUB_MOUNT_THING": "C:/Users/test/thing"},
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
def make_client(tree: Path, backend: FakeBackend, workers: FakeWorkers):
    def factory(**overrides) -> TestClient:
        app = create_app(
            make_settings(tree, **overrides),
            backend,
            httpx2.MockTransport(workers),
            poll_s=0.01,
            vram_wait_s=0.02,
        )
        return TestClient(app)

    return factory


@pytest.fixture
def client(make_client):
    with make_client() as c:
        yield c


def submit(client: TestClient, entry: str, params: dict | None = None, files=None, **extra) -> str:
    data = {"entry": entry, "params": json.dumps(params or {})}
    data.update({k: str(v).lower() if isinstance(v, bool) else v for k, v in extra.items()})
    response = client.post("/api/jobs", data=data, files=files)
    assert response.status_code == 202, response.text
    return response.json()["job_id"]


def wait_job(client: TestClient, job_id: str, timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] in ("done", "error", "cancelled"):
            return job
        time.sleep(0.01)
    raise AssertionError(f"job did not finish: {job}")


def wait_state(client: TestClient, job_id: str, state: str, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if client.get(f"/api/jobs/{job_id}").json()["state"] == state:
            return
        time.sleep(0.01)
    raise AssertionError(f"job never became {state}")


def entry_states(client: TestClient) -> dict[str, str]:
    return {e["name"]: e["state"] for e in client.get("/api/ps").json()["entries"]}
