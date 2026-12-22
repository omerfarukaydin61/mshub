# services/hunyuan3d — build context: bu dizin. Şekil Hunyuan3D-2.1, doku 2.0 (karar 0010).
# torch 2.11.0+cu130: sm_120 içerir; ortak 2.16 tabanı değil (torch.jit.script yok, 06).

# 1) Upstream kod + arka plan silme modeli (git ve curl yalnız bu aşamada).
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim AS upstream

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

# Paket değiller: sabit commit'lerden yalnız gereken dizinler ve lisanslar alınır.
# 2.1 → hy3dshape (şekil); 2.0 → hy3dgen.texgen (doku) ve custom_rasterizer'ın kaynağı.
# texgen'in differentiable_renderer'ı derlenmez: upstream de göreli içe aktarmayla aynı
# dizindeki saf Python mesh_processor.py'yi kullanır.
ARG HY3D21_REPO=https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1
ARG HY3D21_COMMIT=82920d643c0dc2f7bfd7255f45f62d386edfe60c
ARG HY3D20_REPO=https://github.com/Tencent-Hunyuan/Hunyuan3D-2
ARG HY3D20_COMMIT=f8db63096c8282cb27354314d896feba5ba6ff8a
RUN fetch() { \
        git init -q "$1" && cd "$1" \
        && git remote add origin "$2" \
        && git sparse-checkout set --no-cone $4 \
        && git fetch -q --depth 1 --filter=blob:none origin "$3" \
        && git checkout -q FETCH_HEAD; \
    } \
    && fetch /src/h21 "$HY3D21_REPO" "$HY3D21_COMMIT" "/hy3dshape/hy3dshape/ /LICENSE" \
    && fetch /src/h20 "$HY3D20_REPO" "$HY3D20_COMMIT" "/hy3dgen/__init__.py /hy3dgen/texgen/ /LICENSE" \
    && mkdir -p /opt/hunyuan/hy3dgen \
    && cp -r /src/h21/hy3dshape/hy3dshape /opt/hunyuan/hy3dshape \
    && cp /src/h21/LICENSE /opt/hunyuan/LICENSE-Hunyuan3D-2.1 \
    && cp /src/h20/hy3dgen/__init__.py /opt/hunyuan/hy3dgen/ \
    && cp -r /src/h20/hy3dgen/texgen /opt/hunyuan/hy3dgen/texgen \
    && mv /opt/hunyuan/hy3dgen/texgen/custom_rasterizer /src/custom_rasterizer \
    && cp /src/h20/LICENSE /opt/hunyuan/LICENSE-Hunyuan3D-2

# rembg'nin u2net modeli: rembg 2.0.94'ün kendi adresi ve md5'i; çalışırken indirilmez.
RUN mkdir -p /opt/rembg/models/u2net \
    && curl -fsSL -o /opt/rembg/models/u2net/u2net.onnx \
        https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx \
    && echo "60024c5c889badc19c04ad937298a77b  /opt/rembg/models/u2net/u2net.onnx" | md5sum -c -

# 2) custom_rasterizer (CUDA eklentisi) wheel olarak derlenir. nvcc, torch'un CUDA'sıyla
# aynı ana sürümde olmalı: torch cu130 (çalışma zamanı 13.0.96) → CUDA 13.0.2.
# Mimariler: RTX 20 (7.5), A100 (8.0), RTX 30 ve 40 (8.6 kodu 8.9'da da çalışır), RTX 50 (12.0).
FROM nvidia/cuda:13.0.2-devel-ubuntu24.04 AS rasterizer

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3.12-dev \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:python3.12-trixie-slim /usr/local/bin/uv /usr/local/bin/uv

ENV UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0 \
    TORCH_CUDA_ARCH_LIST="7.5;8.0;8.6;12.0"
RUN --mount=type=cache,target=/root/.cache/uv \
    uv venv -q -p /usr/bin/python3.12 /opt/ext \
    && uv pip install -q -p /opt/ext torch==2.11.0 \
        --index-url https://download.pytorch.org/whl/cu130 \
    && uv pip install -q -p /opt/ext setuptools wheel ninja

COPY --from=upstream /src/custom_rasterizer /src/custom_rasterizer
RUN cd /src/custom_rasterizer \
    && VIRTUAL_ENV=/opt/ext PATH="/opt/ext/bin:$PATH" \
        uv build -q --wheel --no-build-isolation -p /opt/ext/bin/python -o /wheels .

# 3) Bağımlılıklar (uv.lock) + rasterizer wheel'i.
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim AS build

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

# Wheel kilit dosyasında değil (kaynağı upstream commit'i, derlemesi 2. aşama); bağımlılığı
# yalnız torch, o da kilitte.
COPY --from=rasterizer /wheels /wheels
RUN uv pip install -q -p /app/.venv/bin/python --no-deps /wheels/*.whl

# 4) Çalışma: aynı Python tabanı, git ve derleyici yok.
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim

# pymeshlab'ın gömülü Qt/OpenGL kütüphanelerinin istediği, slim tabanda olmayan paylaşımlı
# kütüphaneler (ldd ile bulundu; ekran açılmaz, yalnız yüklenebilmeleri için).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libgl1 libopengl0 libx11-6 libxcb1 libfontconfig1 libfreetype6 \
        libcom-err2 libp11-kit0 libgpg-error0 \
    && rm -rf /var/lib/apt/lists/*

# expandable_segments: şekil↔doku takasında parçalanmayı azaltır; boyamanın ayrılmış tepesi
# 13,7 → 11,5 GB (Faz 6 ölçümü).
ENV PYTHONUNBUFFERED=1 \
    PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/opt/hunyuan \
    U2NET_HOME=/opt/rembg \
    HOME=/tmp \
    XDG_CACHE_HOME=/tmp/.cache \
    HF_HOME=/tmp/hf

COPY --from=upstream /opt /opt
COPY --from=build /app /app
WORKDIR /app

# Yalnız /tmp'ye yazar; ağırlıklar salt-okur bağlı HF cache'ten: root dışı kullanıcı.
RUN useradd --system --uid 999 --no-create-home worker
USER worker

EXPOSE 8000
ENTRYPOINT []
CMD ["python", "-m", "mshub_hunyuan3d"]
