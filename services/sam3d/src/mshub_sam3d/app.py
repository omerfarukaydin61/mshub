"""Worker sözleşmesi (mshub-docs/03-sozlesmeler.md §2): `GET /healthz`, `POST /api/infer`.

Model arka planda yüklenir; o sırada `/healthz` 503 döner. Yükleme başarısız olursa
süreç çıkar (hub öğeyi `error`'a düşürür, log'da sebep kalır).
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

from mshub_sam3d.core import (
    BadRequest,
    Reconstructor,
    build_zip,
    load_image,
    load_mask,
    merge,
    parse_query,
)

log = logging.getLogger("mshub_sam3d")

# Tek parçanın üst sınırı (Starlette varsayılanı 1 MB; görüntüler daha büyük).
MAX_PART_BYTES = 1024 * 1024 * 1024


def error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def exit_process(exc: BaseException) -> None:
    os._exit(1)


def create_app(
    loader: Callable[[], Reconstructor],
    on_load_error: Callable[[BaseException], None] = exit_process,
) -> FastAPI:
    holder: dict[str, Reconstructor] = {}
    started = time.monotonic()
    busy = asyncio.Lock()

    def load() -> None:
        try:
            holder["model"] = loader()
        except BaseException as exc:  # noqa: BLE001 — her yükleme hatası süreci bitirir
            log.error("model yüklenemedi:\n%s", traceback.format_exc())
            on_load_error(exc)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        threading.Thread(target=load, name="model-load", daemon=True).start()
        yield

    app = FastAPI(title="mshub-sam3d", lifespan=lifespan)

    @app.get("/healthz")
    def healthz() -> JSONResponse:
        if "model" in holder:
            return JSONResponse({"status": "ready"})
        return JSONResponse(
            {
                "status": "loading",
                "message": f"model yükleniyor ({time.monotonic() - started:.0f} sn)",
            },
            status_code=503,
        )

    @app.post("/api/infer")
    async def infer(request: Request) -> Response:
        model = holder.get("model")
        if model is None:
            return error(503, "model henüz yüklenmedi")
        if busy.locked():
            return error(409, "worker meşgul; hub işleri sıraya koymalı")
        async with busy:
            form = await request.form(max_part_size=MAX_PART_BYTES)
            raw = form.get("params")
            if not isinstance(raw, str):
                return error(400, "'params' alanı (JSON) eksik")
            try:
                params: Any = json.loads(raw)
            except json.JSONDecodeError as exc:
                return error(400, f"'params' geçerli JSON değil: {exc}")
            if not isinstance(params, dict):
                return error(400, "'params' bir JSON nesnesi olmalı")
            upload = form.get("image")
            if not isinstance(upload, UploadFile):
                return error(400, "--image (dosya) eksik")
            mask_upload = form.get("mask")
            try:
                image = load_image(await upload.read())
                mask = (
                    load_mask(await mask_upload.read())
                    if isinstance(mask_upload, UploadFile)
                    else None
                )
                rgba, mask_source = merge(image, mask)
                query = parse_query(params)
            except BadRequest as exc:
                return error(400, str(exc))
            try:
                result = await asyncio.to_thread(model.reconstruct, rgba, query)
                body = await asyncio.to_thread(
                    build_zip, rgba, upload.filename, mask_source, query, result
                )
            except Exception as exc:  # noqa: BLE001 — model hatası 500, konteyner ayakta
                log.error("üretim başarısız:\n%s", traceback.format_exc())
                return error(500, f"3B model üretilemedi: {type(exc).__name__}: {exc}")
            log.info(
                "%s %dx%d maske=%s steps=%d seed=%d → %d üçgen, %d gaussian",
                upload.filename,
                *rgba.size,
                mask_source,
                query.steps,
                query.seed,
                result.faces,
                result.gaussians,
            )
            return Response(body, media_type="application/zip")

    return app
