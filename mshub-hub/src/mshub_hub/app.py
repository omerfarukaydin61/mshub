"""Hub HTTP uygulaması (mshub-docs/03-sozlesmeler.md §4).

Faz 0: yalnız sağlık ucu. Katalog, yaşam döngüsü ve iş uçları Faz 2'de eklenir.
"""

from fastapi import FastAPI

from mshub_hub import __version__

app = FastAPI(title="mshub-hub", version=__version__)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "version": __version__}
