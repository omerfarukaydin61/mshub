# mshub-hub — build context: bu dizin. uv'nin iki adımlı kilitli kurulumu:
# bağımlılık katmanı kaynaktan önce (yalnız pyproject/uv.lock değişince yeniden kurulur).
#
# Aşamalar: `base` (ortak) → `test` (dev bağımlılıkları; entegrasyon testleri, compose
# `hub-test`) → `runtime` (son aşama; compose'un varsayılan hedefi).
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim AS base

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_DEV=1

# Öğe imajlarını derlemek için docker CLI + buildx (BuildKit: öğe Dockerfile'ları
# `RUN --mount=type=cache` kullanır). Sürüm Docker Desktop motoruna eşit tutulur
# (mshub-docs/06-ortam.md).
COPY --from=docker:29.5.2-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker:29.5.2-cli /usr/local/libexec/docker/cli-plugins/docker-buildx \
     /usr/local/libexec/docker/cli-plugins/docker-buildx

WORKDIR /app

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project

COPY . /app
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked

ENV PATH="/app/.venv/bin:$PATH"

# Entegrasyon testleri: testler imaja girmez, repodan (/src) salt-okur okunur.
FROM base AS test
ENV UV_NO_DEV=0 \
    PYTHONDONTWRITEBYTECODE=1
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --dev
WORKDIR /src/mshub-hub
CMD ["pytest", "-p", "no:cacheprovider", "-m", "integration", "-v", "-s", "tests/integration"]

FROM base AS runtime
# Root kalır: Docker soketine erişim (kararlar/0002). Docker Desktop'ta Windows
# bind-mount'larında dosya sahipliği host kullanıcısına eşlenir; chown/gosu gerekmez.
EXPOSE 7700
ENTRYPOINT []
CMD ["python", "-m", "mshub_hub"]
