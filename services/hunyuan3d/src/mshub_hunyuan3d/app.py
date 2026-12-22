"""Worker contract (mshub-docs/03-contracts.md §2): `GET /healthz`, `POST /api/infer`.

The model loads in the background; meanwhile `/healthz` returns 503. If loading fails, the
process exits (the hub moves the entry to `error`, the reason stays in the log).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
import time
import traceback
from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.datastructures import UploadFile

from mshub_hunyuan3d.core import (
    BadRequest,
    ShapeGenerator,
    build_zip,
    load_image,
    parse_query,
    should_remove_bg,
)

log = logging.getLogger("mshub_hunyuan3d")

# Upper limit for a single part (Starlette's default is 1 MB; images are larger).
MAX_PART_BYTES = 1024 * 1024 * 1024


def error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def exit_process(exc: BaseException) -> None:
    os._exit(1)


def create_app(
    loader: Callable[[], ShapeGenerator],
    on_load_error: Callable[[BaseException], None] = exit_process,
) -> FastAPI:
    holder: dict[str, ShapeGenerator] = {}
    started = time.monotonic()
    busy = asyncio.Lock()

    def load() -> None:
        try:
            holder["model"] = loader()
        except BaseException as exc:  # noqa: BLE001 — any load error ends the process
            log.error("model failed to load:\n%s", traceback.format_exc())
            on_load_error(exc)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        threading.Thread(target=load, name="model-load", daemon=True).start()
        yield

    app = FastAPI(title="mshub-hunyuan3d", lifespan=lifespan)

    @app.get("/healthz")
    def healthz() -> JSONResponse:
        if "model" in holder:
            return JSONResponse({"status": "ready"})
        return JSONResponse(
            {
                "status": "loading",
                "message": f"loading model ({time.monotonic() - started:.0f} s)",
            },
            status_code=503,
        )

    @app.post("/api/infer")
    async def infer(request: Request) -> Response:
        model = holder.get("model")
        if model is None:
            return error(503, "model not loaded yet")
        if busy.locked():
            return error(409, "worker is busy; the hub should queue jobs")
        async with busy:
            form = await request.form(max_part_size=MAX_PART_BYTES)
            raw = form.get("params")
            if not isinstance(raw, str):
                return error(400, "'params' field (JSON) is missing")
            try:
                params: Any = json.loads(raw)
            except json.JSONDecodeError as exc:
                return error(400, f"'params' is not valid JSON: {exc}")
            if not isinstance(params, dict):
                return error(400, "'params' must be a JSON object")
            upload = form.get("image")
            if not isinstance(upload, UploadFile):
                return error(400, "--image (file) is missing")
            try:
                image = load_image(await upload.read())
                query = parse_query(params)
            except BadRequest as exc:
                return error(400, str(exc))
            remove_bg = should_remove_bg(image, query)
            try:
                shape = await asyncio.to_thread(model.generate, image, query, remove_bg)
                body = await asyncio.to_thread(build_zip, image, upload.filename, query, shape)
            except Exception as exc:  # noqa: BLE001 — model error is a 500, container stays up
                log.error("generation failed:\n%s", traceback.format_exc())
                return error(500, f"could not generate the 3D model: {type(exc).__name__}: {exc}")
            log.info(
                "%s %dx%d bg=%s steps=%d octree=%d seed=%d texture=%s → %d triangles",
                upload.filename,
                *image.size,
                "removed" if shape.background_removed else "kept",
                query.steps,
                query.octree_resolution,
                query.seed,
                "yes" if query.texture else "no",
                shape.faces,
            )
            return Response(body, media_type="application/zip")

    return app
