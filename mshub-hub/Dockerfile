# mshub-hub — build context: this directory. uv's two-step locked install: the dependency
# layer comes before the source (reinstalled only when pyproject/uv.lock changes).
#
# Stages: `base` (shared) → `test` (dev dependencies; integration tests, compose
# `hub-test`) → `runtime` (last stage; compose's default target).
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim AS base

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_DEV=1

# docker CLI + buildx to build entry images (BuildKit: entry Dockerfiles use
# `RUN --mount=type=cache`). The version is kept equal to the Docker Desktop engine
# (mshub-docs/06-environment.md).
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
# Stays root: access to the Docker socket (decisions/0002). On Docker Desktop, file ownership
# on Windows bind mounts maps to the host user; no chown/gosu needed.
EXPOSE 7700
ENTRYPOINT []
CMD ["python", "-m", "mshub_hub"]
