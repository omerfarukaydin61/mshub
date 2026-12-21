# services/echo — build context: bu dizin. uv'nin iki adımlı kilitli kurulumu.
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

# Yalnız /tmp'ye yazar, host'a bağlama yok: root dışı kullanıcı.
RUN useradd --system --uid 999 --no-create-home worker
USER worker

EXPOSE 8000
ENTRYPOINT []
CMD ["python", "-m", "mshub_echo"]
