"""Fake hub: an httpx2 `MockTransport` handler. Response formats follow 03 §4."""

from __future__ import annotations

import io
import json
import zipfile
from email.parser import BytesParser
from email.policy import HTTP
from typing import Any
from urllib.parse import parse_qs

import httpx2
import pytest

from mshub_cli.cli import main

ECHO = {
    "name": "echo",
    "kind": "model",
    "version": "0.1.0",
    "title": "echo — test entry",
    "summary": "Returns its parameters.",
    "description": "Long description with [bracketed] text.",
    "tags": ["test"],
    "gpu": False,
    "vram_gb": 0,
    "port": 8000,
    "idle_timeout": "2m",
    "startup_timeout": "30s",
    "weights": [],
    "mounts": [],
    "env": {},
    "params": [
        {"name": "msg", "type": "string", "required": False, "default": None, "help": "Message"},
        {"name": "file", "type": "file", "required": False, "default": None, "help": "File"},
        {"name": "sleep", "type": "float", "required": False, "default": 0, "help": "Wait"},
        {"name": "fail", "type": "bool", "required": False, "default": False, "help": "Error"},
    ],
    "outputs": [{"path": "result.json", "help": "Parameters"}],
    "ui": None,
    "examples": [{"cmd": "mshub run echo --msg hello", "help": "Message only"}],
    "state": "built",
    "availability": {"status": "startable", "reason": None},
    "image": "mshub-echo:0.1.0",
    "idle_seconds": 120,
}

TYPED = {
    **ECHO,
    "name": "typed",
    "title": "typed",
    "summary": "Every parameter type.",
    "tags": ["demo"],
    "state": "busy",
    "availability": {"status": "ready", "reason": "running a job; new jobs are queued"},
    "params": [
        {"name": "image", "type": "file", "required": True, "default": None, "help": "Image"},
        {"name": "count", "type": "int", "required": False, "default": None, "help": ""},
        {"name": "ratio", "type": "float", "required": False, "default": None, "help": ""},
        {
            "name": "mode",
            "type": "enum",
            "choices": ["fast", "best"],
            "required": False,
            "default": "fast",
            "help": "",
        },
        {"name": "box", "type": "floats", "required": False, "default": None, "help": ""},
        {"name": "cfg", "type": "json", "required": False, "default": None, "help": ""},
        {"name": "flip", "type": "bool", "required": False, "default": None, "help": ""},
    ],
    "examples": [],
}

SAM = {
    **ECHO,
    "name": "sam",
    "title": "SAM",
    "summary": "Segmentation.",
    "gpu": True,
    "vram_gb": 8,
    "state": "absent",
    "availability": {"status": "blocked", "reason": "weights missing → mshub info sam"},
    "weights": [
        {"repo": "facebook/sam3", "present": False, "command": "hf download facebook/sam3"}
    ],
}

GUI = {
    **ECHO,
    "name": "gui",
    "kind": "app",
    "title": "GUI",
    "summary": "App with a UI.",
    "vram_gb": 8,
    "state": "absent",
    "availability": {"status": "startable", "reason": "built on first run"},
    "params": [],
    "examples": [],
    "ui": {"host_port": 18188, "path": "/"},
    "idle_seconds": None,
}

BROKEN = {
    "name": "broken",
    "state": "invalid",
    "error": "kind: 'model' or 'app' [type=literal]",
    "availability": {"status": "blocked", "reason": "invalid manifest → mshub info broken"},
}


def make_zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _form(request: httpx2.Request) -> tuple[dict[str, str], dict[str, tuple[str, bytes]]]:
    ctype = request.headers.get("content-type", "")
    if ctype.startswith("application/x-www-form-urlencoded"):
        return {k: v[0] for k, v in parse_qs(request.content.decode()).items()}, {}
    msg = BytesParser(policy=HTTP).parsebytes(
        f"Content-Type: {ctype}\r\n\r\n".encode() + request.content
    )
    fields: dict[str, str] = {}
    files: dict[str, tuple[str, bytes]] = {}
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        filename = part.get_filename()
        payload = part.get_payload(decode=True)
        if filename is None:
            fields[name] = payload.decode()
        else:
            files[name] = (filename, payload)
    return fields, files


def err(code: str, message: str, hint: str = "", status: int = 409) -> httpx2.Response:
    return httpx2.Response(status, json={"code": code, "error": message, "hint": hint})


class FakeHub:
    def __init__(self) -> None:
        self.entries = {e["name"]: dict(e) for e in (ECHO, TYPED, SAM, GUI, BROKEN)}
        self.requests: list[tuple[str, str]] = []
        self.submitted: list[dict[str, Any]] = []
        self.deleted: list[str] = []
        self.started: list[dict[str, Any]] = []
        self.jobs: dict[str, dict[str, Any]] = {}
        # course of the next job: one state per poll; the last state is terminal
        self.script = ["queued", "running", "done"]
        self.job_error: dict[str, Any] | None = None
        self.result = make_zip({"result.json": b'{"outputs": []}', "files/a.txt": b"A"})
        self.submit_error: httpx2.Response | None = None
        self.start_error: httpx2.Response | None = None
        self.ps = {"entries": [], "vram_used_gb": 0, "vram_budget_gb": 15}
        self.counter = 0

    def _job(self, entry: str, kind: str, params: dict[str, Any]) -> str:
        self.counter += 1
        job_id = f"01JTEST000000000000ABCD{self.counter:04d}"[-26:]
        self.jobs[job_id] = {
            "id": job_id,
            "entry": entry,
            "kind": kind,
            "state": "queued",
            "message": "",
            "error": None,
            "params": params,
            "files": [],
            "created_at": None,
            "started_at": None,
            "finished_at": None,
            "result_size": None,
            "script": list(self.script),
        }
        return job_id

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        path, method = request.url.path, request.method
        self.requests.append((method, path))
        parts = path.strip("/").split("/")
        if path == "/api/catalog":
            return httpx2.Response(200, json=[self._summary(e) for e in self.entries.values()])
        if parts[:2] == ["api", "catalog"]:
            entry = self.entries.get(parts[2])
            if entry is None:
                return err("not_found", f"{parts[2]}: not in the catalog", "mshub ls", 404)
            return httpx2.Response(200, json=entry)
        if path == "/api/ps":
            return httpx2.Response(200, json=self.ps)
        if path == "/api/jobs" and method == "POST":
            if self.submit_error is not None:
                return self.submit_error
            fields, files = _form(request)
            self.submitted.append({"fields": fields, "files": files})
            job_id = self._job(fields["entry"], "run", json.loads(fields.get("params", "{}")))
            return httpx2.Response(202, json={"job_id": job_id})
        if parts[:2] == ["api", "jobs"]:
            job = self.jobs[parts[2]]
            if len(parts) == 4:
                return httpx2.Response(200, content=self.result)
            if method == "DELETE":
                if job["state"] in ("running", "building", "starting"):
                    return err("job_running", "the job is running")
                self.deleted.append(job["id"])
                return httpx2.Response(200, json={"deleted": True, "job": None})
            if job["script"]:
                job["state"] = job["script"].pop(0)
                job["message"] = "#5 [internal] load" if job["state"] == "building" else ""
                if job["state"] == "error":
                    job["error"] = self.job_error
            return httpx2.Response(200, json={k: v for k, v in job.items() if k != "script"})
        if parts[:2] == ["api", "entries"]:
            name, action = parts[2], parts[3]
            if action == "build":
                return httpx2.Response(202, json={"job_id": self._job(name, "build", {})})
            if action == "start":
                if self.start_error is not None:
                    return self.start_error
                self.started.append(json.loads(request.content or b"{}"))
                url = "http://127.0.0.1:18188/" if self.entries[name]["kind"] == "app" else None
                return httpx2.Response(200, json={"state": "ready", "url": url})
            if action == "stop":
                return httpx2.Response(200, json={"state": "built"})
            if action == "logs":
                if request.url.params.get("follow") == "true":
                    return httpx2.Response(200, content=iter([b"one\n", b"two\n"]))
                return httpx2.Response(200, text=f"last {request.url.params['tail']} lines\n")
        return httpx2.Response(404, json={"detail": "Not Found"})

    @staticmethod
    def _summary(e: dict[str, Any]) -> dict[str, Any]:
        if e.get("state") == "invalid":
            return e
        weights = (
            "n/a"
            if not e["weights"]
            else "present"
            if all(w["present"] for w in e["weights"])
            else "missing"
        )
        keys = (
            "name",
            "kind",
            "version",
            "title",
            "summary",
            "tags",
            "state",
            "availability",
            "vram_gb",
        )
        return {**{k: e[k] for k in keys}, "weights": weights}


@pytest.fixture
def hub() -> FakeHub:
    return FakeHub()


@pytest.fixture
def cli(hub, capsys, tmp_path, monkeypatch):
    """`cli("ls")` → (exit code, stdout, stderr); the current folder is tmp_path."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("COLUMNS", "200")  # tests check content, not line wrapping
    opened: list[str] = []

    def run(*argv: str, env: dict[str, str] | None = None) -> tuple[int, str, str]:
        code = main(
            list(argv),
            env={"MSHUB_URL": "http://hub.test"} if env is None else env,
            transport=httpx2.MockTransport(hub.handler),
            browser=opened.append,
            poll_s=0,
            sleep=lambda _: None,
        )
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    run.opened = opened  # type: ignore[attr-defined]
    return run
