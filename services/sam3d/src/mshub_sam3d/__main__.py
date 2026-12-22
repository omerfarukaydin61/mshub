"""Giriş noktası: `python -m mshub_sam3d` — yapılandırma env'den, eksikse hemen hata."""

import logging
import os
import sys

import uvicorn

from mshub_sam3d.app import create_app


def require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        sys.exit(f"{name} tanımlı değil (hub manifestten verir)")
    return value


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    port = int(require("MSHUB_WORKER_PORT"))
    repo = require("MSHUB_SAM3D_REPO")
    depth_repo = require("MSHUB_SAM3D_DEPTH_REPO")

    def loader():
        from mshub_sam3d import model  # torch + sam3d_objects: yalnız konteynerde

        return model.load(repo, depth_repo)

    uvicorn.run(create_app(loader), host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
