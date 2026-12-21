"""Giriş noktası: `python -m mshub_echo` — yapılandırma env'den, eksikse hemen hata."""

import os
import sys

import uvicorn

from mshub_echo.app import create_app, parse_duration


def require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        sys.exit(f"{name} tanımlı değil (hub manifestten verir)")
    return value


def main() -> None:
    port = int(require("MSHUB_WORKER_PORT"))
    load_delay = parse_duration(require("MSHUB_ECHO_LOAD_DELAY"))
    uvicorn.run(create_app(load_delay), host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
