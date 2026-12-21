"""Giriş noktası: `python -m mshub_hub` — ayarları env'den okur, 0.0.0.0'a bağlanır.

Compose portu yalnız 127.0.0.1'e yayınlar (hub Docker soketini tutar).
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
