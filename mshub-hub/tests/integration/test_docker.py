"""Integration tests against real Docker — `make test-integration`.

They run in a container (compose `hub-test`, Docker socket mounted, on the `${MSHUB_NETWORK}`
network): workers can be reached by container name only from that network. The entries are copies
of `services/echo` (`itest-*`); their containers and images are deleted when the tests end.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import time
import zipfile
from contextlib import contextmanager
from pathlib import Path

import docker
import pytest
import yaml
from fastapi.testclient import TestClient

from mshub_hub.app import create_app
from mshub_hub.config import Settings

pytestmark = pytest.mark.integration

ENTRIES = {
    "itest-echo": {"env": {"MSHUB_ECHO_LOAD_DELAY": "1s"}},
    "itest-big-a": {"gpu": True, "vram_gb": 10},
    "itest-big-b": {"gpu": True, "vram_gb": 10},
}
RETENTION_S = 6


@pytest.fixture(scope="module")
def tree(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("itest")
    echo = Path(os.environ.get("MSHUB_ITEST_SRC", "/src")) / "services" / "echo"
    ignore = shutil.ignore_patterns(".venv", "__pycache__", ".pytest_cache", ".ruff_cache")
    for name, overrides in ENTRIES.items():
        directory = root / "src" / "services" / name
        shutil.copytree(echo, directory, ignore=ignore)
        manifest = yaml.safe_load((directory / "mshub.yaml").read_text(encoding="utf-8"))
        manifest.update(name=name, **overrides)
        (directory / "mshub.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    (root / "hf").mkdir()
    yield root
    client = docker.from_env()
    for container in client.containers.list(all=True, filters={"name": "mshub-itest-"}):
        container.remove(force=True)
    for image in client.images.list(filters={"label": "io.mshub.entry"}):
        if any(tag.startswith("mshub-itest-") for tag in image.tags):
            client.images.remove(image.id, force=True)


@pytest.fixture
def hub(tree: Path):
    settings = Settings(
        port=0,
        jobs_dir=tree / "jobs",
        src_dir=tree / "src",
        hf_cache_dir=tree / "hf",
        job_retention_s=RETENTION_S,
        vram_budget_gb=15,
        reap_interval_s=1,
        network=os.environ["MSHUB_NETWORK"],
        mounts={},
    )

    @contextmanager
    def open_hub():
        """Opens the hub and waits until entries left by earlier tests are adopted."""
        with TestClient(create_app(settings, poll_s=0.05, vram_wait_s=0.2)) as client:
            wait_for(lambda: "starting" not in states(client).values(), 60, "adoption")
            yield client

    return open_hub


def submit(client: TestClient, entry: str, params=None, files=None, **extra) -> str:
    data = {"entry": entry, "params": json.dumps(params or {})}
    data.update({k: str(v).lower() if isinstance(v, bool) else v for k, v in extra.items()})
    response = client.post("/api/jobs", data=data, files=files)
    assert response.status_code == 202, response.text
    return response.json()["job_id"]


def wait_job(client: TestClient, job_id: str, timeout: float = 600, poll: float = 0.2) -> dict:
    deadline = time.monotonic() + timeout
    seen = None
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] != seen:
            seen = job["state"]
            print(f"  [{job['entry']}] {seen}: {job['message'][:100]}")
        if job["state"] in ("done", "error", "cancelled"):
            return job
        time.sleep(poll)
    raise AssertionError(f"job did not finish: {job}")


def states(client: TestClient) -> dict[str, str]:
    return {e["name"]: e["state"] for e in client.get("/api/ps").json()["entries"]}


def wait_for(predicate, timeout: float, what: str) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.2)
    raise AssertionError(f"did not happen: {what}")


def container_id(name: str) -> str | None:
    try:
        return docker.from_env().containers.get(f"mshub-{name}").id
    except docker.errors.NotFound:
        return None


def test_cold_and_warm_job(hub):
    with hub() as client:
        files = {"file": ("input.txt", b"hello world", "text/plain")}
        job = wait_job(client, submit(client, "itest-echo", {"msg": "cold"}, files=files))
        assert job["state"] == "done", job
        archive = zipfile.ZipFile(io.BytesIO(client.get(f"/api/jobs/{job['id']}/result").content))
        result = json.loads(archive.read("result.json"))
        assert result["params"]["msg"] == "cold"
        assert archive.read("files/input.txt") == b"hello world"
        assert states(client)["itest-echo"] == "ready"

        timings = []
        for i in range(5):
            start = time.perf_counter()
            job_id = submit(client, "itest-echo", {"msg": f"warm-{i}"})
            job = wait_job(client, job_id, timeout=10, poll=0.01)
            assert job["state"] == "done"
            assert client.get(f"/api/jobs/{job_id}/result").status_code == 200
            timings.append(time.perf_counter() - start)
        print(f"  warm round trip (s): {', '.join(f'{t:.3f}' for t in timings)}")
        assert max(timings) < 1.0


def test_failed_job_keeps_entry_ready(hub):
    with hub() as client:
        job = wait_job(client, submit(client, "itest-echo", {"fail": True}))
        assert job["state"] == "error" and job["error"]["code"] == "infer_failed"
        assert states(client)["itest-echo"] == "ready"


def test_eviction(hub):
    with hub() as client:
        assert wait_job(client, submit(client, "itest-big-a"))["state"] == "done"
        assert wait_job(client, submit(client, "itest-big-b"))["state"] == "done"
        current = states(client)
        assert current.get("itest-big-b") == "ready" and "itest-big-a" not in current
        assert container_id("itest-big-a") is None
        assert client.get("/api/ps").json()["vram_used_gb"] == 10


def test_vram_busy_and_wait(hub):
    with hub() as client:
        holder = submit(client, "itest-big-a", {"sleep": 4})  # evicts big-b
        wait_for(lambda: states(client).get("itest-big-a") == "busy", 120, "big-a busy")
        refused = wait_job(client, submit(client, "itest-big-b"))
        assert refused["error"]["code"] == "vram_busy", refused
        assert "itest-big-a 10 GB (busy)" in refused["error"]["error"]

        waiting = submit(client, "itest-big-b", wait=True)
        assert wait_job(client, holder)["state"] == "done"
        assert wait_job(client, waiting)["state"] == "done"
        assert "itest-big-a" not in states(client)


def test_idle_stop(hub):
    with hub() as client:
        assert wait_job(client, submit(client, "itest-echo", keep="2s"))["state"] == "done"
        wait_for(lambda: "itest-echo" not in states(client), 10, "idle stop")
        assert container_id("itest-echo") is None


def test_adoption_after_restart(hub):
    with hub() as client:
        assert client.post("/api/entries/itest-echo/start", json={}).json()["state"] == "ready"
    before = container_id("itest-echo")
    with hub() as client:
        assert states(client).get("itest-echo") == "ready"
        assert wait_job(client, submit(client, "itest-echo"))["state"] == "done"
        assert container_id("itest-echo") == before


def test_retention_removes_old_results(hub):
    with hub() as client:
        job = wait_job(client, submit(client, "itest-echo"))
        assert client.get(f"/api/jobs/{job['id']}/result").status_code == 200
        wait_for(
            lambda: client.get(f"/api/jobs/{job['id']}").status_code == 404,
            RETENTION_S + 5,
            "retention cleanup",
        )
