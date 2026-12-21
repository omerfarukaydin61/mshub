# services/sam3 — build context: bu dizin. torch 2.10.0+cu128 + sam3 (karar 0009).
# Ortak 2.16/cu132 tabanı kullanılmaz: sam3, torch 2.16'da kaldırılan torch.jit.script'i kullanır.

# 1) Bağımlılıklar: sam3 bir git kaynağı, uv'nin git'e ihtiyacı var (yalnız bu aşamada).
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim AS build

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_DEV=1 \
    UV_PYTHON_DOWNLOADS=0

WORKDIR /app

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project

COPY . /app
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked

# 2) Çalışma: aynı Python tabanı, git yok.
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim

ENV PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    HOME=/tmp \
    XDG_CACHE_HOME=/tmp/.cache \
    HF_HOME=/tmp/hf

COPY --from=build /app /app
WORKDIR /app

# Yalnız /tmp'ye yazar; ağırlıklar salt-okur bağlı HF cache'ten: root dışı kullanıcı.
RUN useradd --system --uid 999 --no-create-home worker
USER worker

EXPOSE 8000
ENTRYPOINT []
CMD ["python", "-m", "mshub_sam3"]
