"""Entry point: `python -m mshub_sam3`; configuration from env, missing values fail at once."""

import logging
import os
import sys

import uvicorn

from mshub_sam3.app import create_app


def require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        sys.exit(f"{name} is not set (the hub provides it from the manifest)")
    return value


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    port = int(require("MSHUB_WORKER_PORT"))
    repo = require("MSHUB_SAM3_REPO")
    checkpoint = require("MSHUB_SAM3_CHECKPOINT")

    def loader():
        from mshub_sam3 import model  # torch + sam3: only in the container

        return model.load(repo, checkpoint)

    uvicorn.run(create_app(loader), host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
