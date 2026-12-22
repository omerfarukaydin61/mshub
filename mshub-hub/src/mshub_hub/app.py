"""Hub HTTP API'si — mshub-docs/03-sozlesmeler.md §4."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import PurePosixPath
from typing import Any

import httpx2
from fastapi import FastAPI, Request
from fastapi.responses import (
    FileResponse,
    JSONResponse,
    PlainTextResponse,
    Response,
    StreamingResponse,
)
from pydantic import BaseModel
from starlette.datastructures import UploadFile

from mshub_hub import __version__
from mshub_hub.catalog import Catalog
from mshub_hub.config import Settings
from mshub_hub.docker_backend import DockerBackend, DockerSDKBackend
from mshub_hub.errors import HubError
from mshub_hub.jobs import JobManager
from mshub_hub.supervisor import Supervisor

# Yüklenen dosya başına üst sınır; Starlette'in varsayılanı 1 MB'tır (03 §2).
MAX_PART_SIZE = 16 * 1024**3

log = logging.getLogger(__name__)


class StartBody(BaseModel):
    keep: str | None = None
    evict: bool = False
    wait: bool = False


def _form_bool(value: Any, name: str) -> bool:
    if value in (None, "", "false", "0"):
        return False
    if value in ("true", "1"):
        return True
    raise HubError("bad_params", f"{name}: true/false bekleniyor, gelen {value!r}", "", 400)


def _invalid(name: str, error: str | None) -> dict[str, Any]:
    reason = f"manifest geçersiz → mshub info {name}"
    return {
        "name": name,
        "state": "invalid",
        "error": error,
        "availability": {"status": "blocked", "reason": reason},
    }


def _safe_filename(filename: str | None, fallback: str) -> str:
    name = PurePosixPath((filename or "").replace("\\", "/")).name
    return fallback if name in ("", ".", "..") else name


async def _housekeeping(sup: Supervisor, jobs: JobManager, interval: int) -> None:
    while True:
        await asyncio.sleep(interval)
        try:
            await sup.reap_once()
            jobs.cleanup_once()
        except Exception:
            log.exception("boşta toplayıcı hatası")


def create_app(
    settings: Settings,
    backend: DockerBackend | None = None,
    transport: httpx2.AsyncBaseTransport | None = None,
    *,
    poll_s: float = 0.25,
    vram_wait_s: float = 1.0,
) -> FastAPI:
    """`backend` ve `transport` testler içindir; verilmezse gerçek Docker ve ağ kullanılır."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        http = httpx2.AsyncClient(transport=transport) if transport else httpx2.AsyncClient()
        docker = backend if backend is not None else DockerSDKBackend()
        catalog = Catalog(settings.src_dir, settings.hf_cache_dir)
        sup = Supervisor(settings, catalog, docker, http, poll_s=poll_s, vram_wait_s=vram_wait_s)
        jobs = JobManager(settings, catalog, sup, http)
        jobs.load()
        await sup.adopt()
        app.state.backend, app.state.catalog, app.state.sup, app.state.jobs = (
            docker,
            catalog,
            sup,
            jobs,
        )
        housekeeping = asyncio.create_task(_housekeeping(sup, jobs, settings.reap_interval_s))
        try:
            yield
        finally:
            housekeeping.cancel()
            await jobs.shutdown()
            await sup.shutdown()
            await http.aclose()

    app = FastAPI(title="mshub-hub", version=__version__, lifespan=lifespan)

    @app.exception_handler(HubError)
    async def hub_error(request: Request, exc: HubError) -> JSONResponse:
        return JSONResponse(exc.to_dict(), status_code=exc.status)

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    # ── katalog ──────────────────────────────────────────────────────────────

    @app.get("/api/catalog")
    async def catalog_list(request: Request) -> list[dict[str, Any]]:
        catalog: Catalog = request.app.state.catalog
        sup: Supervisor = request.app.state.sup
        images = await asyncio.to_thread(request.app.state.backend.images)
        out = []
        for name, entry in catalog.refresh().items():
            m = entry.manifest
            if m is None:
                out.append(_invalid(name, entry.error))
                continue
            built = m.image in images
            weights = catalog.weights(m)
            out.append(
                {
                    "name": name,
                    "kind": m.kind,
                    "version": m.version,
                    "title": m.title,
                    "summary": m.summary,
                    "tags": m.tags,
                    "state": sup.state_of(name, m, built),
                    "availability": sup.availability(m, built),
                    "weights": (
                        "n/a"
                        if not weights
                        else "present"
                        if all(w.present for w in weights)
                        else "missing"
                    ),
                    "vram_gb": m.vram_gb,
                }
            )
        return out

    @app.get("/api/catalog/{name}")
    async def catalog_entry(name: str, request: Request) -> dict[str, Any]:
        catalog: Catalog = request.app.state.catalog
        entry = catalog.get(name)
        m = entry.manifest
        if m is None:
            return _invalid(name, entry.error)
        built = await asyncio.to_thread(request.app.state.backend.image_exists, m.image)
        sup: Supervisor = request.app.state.sup
        return {
            **m.model_dump(mode="json"),
            "state": sup.state_of(name, m, built),
            "availability": sup.availability(m, built),
            "weights": [w.to_dict() for w in catalog.weights(m)],
            "image": m.image,
            "idle_seconds": m.idle_seconds,
        }

    # ── öğeler ───────────────────────────────────────────────────────────────

    @app.post("/api/entries/{name}/build", status_code=202)
    async def build(name: str, request: Request, clean: bool = False) -> dict[str, str]:
        job = await request.app.state.jobs.submit_build(name, clean=clean)
        return {"job_id": job.id}

    @app.post("/api/entries/{name}/start")
    async def start(name: str, request: Request, body: StartBody | None = None) -> dict[str, Any]:
        body = body or StartBody()
        rt = await request.app.state.sup.ensure_running(
            name, keep=body.keep, evict=body.evict, wait=body.wait
        )
        return {"state": rt.state, "url": rt.url}

    @app.post("/api/entries/{name}/stop")
    async def stop(name: str, request: Request) -> dict[str, str]:
        sup: Supervisor = request.app.state.sup
        await sup.stop(name)
        m = request.app.state.catalog.manifest(name)
        built = await asyncio.to_thread(request.app.state.backend.image_exists, m.image)
        return {"state": sup.state_of(name, m, built)}

    @app.get("/api/entries/{name}/logs", response_class=PlainTextResponse)
    async def logs(name: str, request: Request, tail: int = 200, follow: bool = False) -> Response:
        sup: Supervisor = request.app.state.sup
        if follow:
            # Eşzamanlı üreteç; Starlette onu iş parçacığında tüketir.
            stream = await sup.follow_logs(name, tail)
            return StreamingResponse(stream, media_type="text/plain; charset=utf-8")
        return PlainTextResponse(await sup.logs(name, tail))

    @app.get("/api/ps")
    def ps(request: Request) -> dict[str, Any]:
        return request.app.state.sup.ps()

    # ── işler ────────────────────────────────────────────────────────────────

    @app.post("/api/jobs", status_code=202)
    async def submit_job(request: Request) -> dict[str, str]:
        async with request.form(max_part_size=MAX_PART_SIZE) as form:
            entry = form.get("entry")
            if not isinstance(entry, str) or not entry:
                raise HubError("bad_params", "'entry' alanı gerekli", "", 400)
            raw = form.get("params") or "{}"
            try:
                params = json.loads(raw) if isinstance(raw, str) else None
            except ValueError as exc:
                raise HubError("bad_params", f"params geçerli JSON değil: {exc}", "", 400) from exc
            if not isinstance(params, dict):
                raise HubError("bad_params", "params bir JSON nesnesi olmalı", "", 400)
            uploads = [
                (key, _safe_filename(value.filename, key), value.file)
                for key, value in form.multi_items()
                if isinstance(value, UploadFile)
            ]
            keep = form.get("keep")
            job = await request.app.state.jobs.submit_run(
                entry,
                params,
                uploads,
                keep=keep if isinstance(keep, str) and keep else None,
                evict=_form_bool(form.get("evict"), "evict"),
                wait=_form_bool(form.get("wait"), "wait"),
            )
        return {"job_id": job.id}

    @app.get("/api/jobs/{job_id}")
    def job_status(job_id: str, request: Request) -> dict[str, Any]:
        return request.app.state.jobs.get(job_id).public()

    @app.get("/api/jobs/{job_id}/result")
    def job_result(job_id: str, request: Request) -> FileResponse:
        jobs: JobManager = request.app.state.jobs
        path = jobs.result_path(job_id)
        job = jobs.get(job_id)
        return FileResponse(
            path, media_type="application/zip", filename=f"{job.entry}-{job.id}.zip"
        )

    @app.delete("/api/jobs/{job_id}")
    def job_delete(job_id: str, request: Request) -> dict[str, Any]:
        job = request.app.state.jobs.delete(job_id)
        return {"deleted": job is None, "job": job.public() if job else None}

    return app
