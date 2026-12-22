"""Worker contract: `GET /healthz`, `POST /api/infer` (multipart → zip).

Echoes back the parameters and input files instead of running a real model. The `sleep` and
`fail` parameters imitate a slow and a failing job; the load delay at startup makes `/healthz`
return 503 first. This is the skeleton to copy when writing a new worker.
"""

from __future__ import annotations

import asyncio
import io
import json
import re
import time
import zipfile
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.datastructures import UploadFile

# Upper limit for a single part (file or field). Starlette's default is 1 MB; input files can
# be larger.
MAX_PART_BYTES = 1024 * 1024 * 1024


def parse_duration(value: str) -> float:
    """`2s` / `1m` / `0s` → seconds."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([smh])", value.strip())
    if not m:
        raise ValueError(f"invalid duration: {value!r} (e.g. 2s, 1m)")
    return float(m.group(1)) * {"s": 1, "m": 60, "h": 3600}[m.group(2)]


def error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def create_app(load_delay_s: float) -> FastAPI:
    app = FastAPI(title="mshub-echo")
    started = time.monotonic()
    busy = asyncio.Lock()

    def remaining_load() -> float:
        return max(0.0, load_delay_s - (time.monotonic() - started))

    @app.get("/healthz")
    def healthz() -> JSONResponse:
        left = remaining_load()
        if left > 0:
            return JSONResponse(
                {"status": "loading", "message": f"loading model ({left:.1f} s left)"},
                status_code=503,
            )
        return JSONResponse({"status": "ready"})

    @app.post("/api/infer")
    async def infer(request: Request) -> Response:
        if remaining_load() > 0:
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

            sleep = params.get("sleep", 0)
            if isinstance(sleep, bool) or not isinstance(sleep, (int, float)) or sleep < 0:
                return error(400, "'sleep' must be zero or a positive number")
            await asyncio.sleep(sleep)
            if params.get("fail") is True:
                return error(500, "requested failure (fail=true)")

            uploads = [
                (key, value) for key, value in form.multi_items() if isinstance(value, UploadFile)
            ]
            return Response(await build_zip(params, uploads), media_type="application/zip")

    return app


async def build_zip(params: dict[str, Any], uploads: list[tuple[str, UploadFile]]) -> bytes:
    """result.json + `files/<file name>` (on a collision `files/<param>_<file name>`)."""
    buffer = io.BytesIO()
    outputs: list[str] = []
    files: list[dict[str, Any]] = []
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for param, upload in uploads:
            name = safe_name(upload.filename or param)
            path = f"files/{name}"
            if path in outputs:
                path = f"files/{param}_{name}"
            data = await upload.read()
            zf.writestr(path, data)
            outputs.append(path)
            files.append(
                {"param": param, "filename": upload.filename, "size": len(data), "path": path}
            )
        result = {"outputs": ["result.json", *outputs], "params": params, "files": files}
        zf.writestr("result.json", json.dumps(result, ensure_ascii=False, indent=2))
    return buffer.getvalue()


def safe_name(filename: str) -> str:
    """Drop path components, keep only the file name (no escaping the directory inside the zip)."""
    name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name if name not in {"", ".", ".."} else "file"
