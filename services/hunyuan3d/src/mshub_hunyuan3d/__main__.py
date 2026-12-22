"""Entry point: `python -m mshub_hunyuan3d`; configuration from env, missing values fail at once."""

import logging
import os
import sys

import uvicorn

from mshub_hunyuan3d.app import create_app


def require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        sys.exit(f"{name} is not set (the hub provides it from the manifest)")
    return value


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    port = int(require("MSHUB_WORKER_PORT"))
    repo = require("MSHUB_HUNYUAN3D_SHAPE_REPO")
    subfolder = require("MSHUB_HUNYUAN3D_SHAPE_SUBFOLDER")
    texture_repo = require("MSHUB_HUNYUAN3D_TEXTURE_REPO")

    def loader():
        from mshub_hunyuan3d import model  # torch + hy3dshape/hy3dgen: only in the container

        return model.load(repo, subfolder, texture_repo)

    uvicorn.run(create_app(loader), host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
