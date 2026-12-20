"""Giriş noktası: `python -m mshub_hub` — portu env'den okur, 0.0.0.0'a bağlanır."""

import os
import sys

import uvicorn


def main() -> None:
    port = os.environ.get("MSHUB_HUB_PORT")
    if not port:
        sys.exit("MSHUB_HUB_PORT tanımlı değil (docker-compose.yml / .env)")
    uvicorn.run("mshub_hub.app:app", host="0.0.0.0", port=int(port))


if __name__ == "__main__":
    main()
