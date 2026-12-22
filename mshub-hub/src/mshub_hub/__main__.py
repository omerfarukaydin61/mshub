"""Entry point: `python -m mshub_hub` — reads settings from env, binds to 0.0.0.0.

Compose publishes the port only to 127.0.0.1 (the hub holds the Docker socket).
"""

import logging
import os
import sys

import uvicorn

from mshub_hub.app import create_app
from mshub_hub.config import ConfigError, Settings


def main() -> None:
    try:
        settings = Settings.from_env(os.environ)
    except ConfigError as exc:
        sys.exit(f"mshub-hub: {exc}")
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    uvicorn.run(create_app(settings), host="0.0.0.0", port=settings.port)


if __name__ == "__main__":
    main()
