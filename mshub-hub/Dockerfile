# mshub-hub — build context: bu dizin. uv'nin iki adımlı kilitli kurulumu:
# bağımlılık katmanı kaynaktan önce (yalnız pyproject/uv.lock değişince yeniden kurulur).
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_DEV=1

WORKDIR /app

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project

COPY . /app
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked

ENV PATH="/app/.venv/bin:$PATH"

# Root kalır: Docker soketine erişim (kararlar/0002). Docker Desktop'ta Windows
# bind-mount'larında dosya sahipliği host kullanıcısına eşlenir; chown/gosu gerekmez.
EXPOSE 7700
ENTRYPOINT []
CMD ["python", "-m", "mshub_hub"]
