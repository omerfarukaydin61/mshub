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

from mshub_hunyuan3d.core import (
    BadRequest,
    ShapeGenerator,
    build_zip,
    load_image,
    parse_query,
    should_remove_bg,
)

log = logging.getLogger("mshub_hunyuan3d")

# Tek parçanın üst sınırı (Starlette varsayılanı 1 MB; görüntüler daha büyük).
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
        except BaseException as exc:  # noqa: BLE001 — her yükleme hatası süreci bitirir
            log.error("model yüklenemedi:\n%s", traceback.format_exc())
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
            try:
                image = load_image(await upload.read())
                query = parse_query(params)
            except BadRequest as exc:
                return error(400, str(exc))
            remove_bg = should_remove_bg(image, query)
            try:
                shape = await asyncio.to_thread(model.generate, image, query, remove_bg)
                body = await asyncio.to_thread(build_zip, image, upload.filename, query, shape)
            except Exception as exc:  # noqa: BLE001 — model hatası 500, konteyner ayakta
                log.error("üretim başarısız:\n%s", traceback.format_exc())
                return error(500, f"3B model üretilemedi: {type(exc).__name__}: {exc}")
            log.info(
                "%s %dx%d bg=%s steps=%d octree=%d seed=%d doku=%s → %d üçgen",
                upload.filename,
                *image.size,
                "silindi" if shape.background_removed else "korundu",
                query.steps,
                query.octree_resolution,
                query.seed,
                "var" if query.texture else "yok",
                shape.faces,
            )
            return Response(body, media_type="application/zip")

    return app
