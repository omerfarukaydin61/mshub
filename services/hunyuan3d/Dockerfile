# services/hunyuan3d — build context: this directory. Shape Hunyuan3D-2.1, texture 2.0
# (decision 0010). torch 2.11.0+cu130: includes sm_120; not the shared 2.16 base (it has no
# torch.jit.script, 06).

# 1) Upstream code + background removal model (git and curl only in this stage).
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim AS upstream

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

# They are not packages: only the needed directories and licenses are taken from pinned commits.
# 2.1 → hy3dshape (shape); 2.0 → hy3dgen.texgen (texture) and the source of custom_rasterizer.
# texgen's differentiable_renderer is not compiled: upstream too uses the pure Python
# mesh_processor.py in the same directory through a relative import.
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

# rembg's u2net model: rembg 2.0.94's own URL and md5; not downloaded at runtime.
RUN mkdir -p /opt/rembg/models/u2net \
    && curl -fsSL -o /opt/rembg/models/u2net/u2net.onnx \
        https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx \
    && echo "60024c5c889badc19c04ad937298a77b  /opt/rembg/models/u2net/u2net.onnx" | md5sum -c -

# 2) custom_rasterizer (a CUDA extension) is built as a wheel. nvcc must have the same major
# version as torch's CUDA: torch cu130 (runtime 13.0.96) → CUDA 13.0.2.
# Architectures: RTX 20 (7.5), A100 (8.0), RTX 30 and 40 (8.6 code also runs on 8.9), RTX 50 (12.0).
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

# 3) Dependencies (uv.lock) + the rasterizer wheel.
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

# The wheel is not in the lock file (its source is the upstream commit, its build is stage 2);
# its only dependency is torch, which is in the lock.
COPY --from=rasterizer /wheels /wheels
RUN uv pip install -q -p /app/.venv/bin/python --no-deps /wheels/*.whl

# 4) Runtime: same Python base, no git and no compiler.
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim

# Shared libraries that pymeshlab's bundled Qt/OpenGL libraries need and the slim base lacks
# (found with ldd; no display is opened, they only have to be loadable).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libgl1 libopengl0 libx11-6 libxcb1 libfontconfig1 libfreetype6 \
        libcom-err2 libp11-kit0 libgpg-error0 \
    && rm -rf /var/lib/apt/lists/*

# expandable_segments: reduces fragmentation in the shape↔texture swap; the reserved peak of
# painting went from 13.7 to 11.5 GB (Phase 6 measurement).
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

# Writes only to /tmp; weights come from the read-only mounted HF cache: non-root user.
RUN useradd --system --uid 999 --no-create-home worker
USER worker

EXPOSE 8000
ENTRYPOINT []
CMD ["python", "-m", "mshub_hunyuan3d"]
