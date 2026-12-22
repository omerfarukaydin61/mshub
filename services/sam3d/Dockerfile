# services/sam3d — build context: this directory. SAM 3D Objects (decision 0012).
# Upstream is pinned to torch 2.5.1 cu121 (no sm_120); here torch 2.8.0 cu128: the latest
# version with a prebuilt kaolin wheel. pytorch3d and gsplat are built in a separate stage.

# 1) Upstream code (git only in this stage).
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim AS upstream

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# sam3d_objects is not installed as a package: only the source directory and the license, from a
# pinned commit. pytorch3d and gsplat: the commits in upstream's requirements.p3d/inference.txt.
# dinov2: the condition encoder loads it with torch.hub; the code is in the image, no GitHub
# access at runtime.
# fetch tries three times: DNS in Docker Desktop's build network occasionally does not answer.
ARG S3D_REPO=https://github.com/facebookresearch/sam-3d-objects
ARG S3D_COMMIT=f91db411c50efee93d8db7aeb323885650f6f722
ARG P3D_REPO=https://github.com/facebookresearch/pytorch3d
ARG P3D_COMMIT=75ebeeaea0908c5527e7b1e305fbc7681382db47
ARG GSPLAT_REPO=https://github.com/nerfstudio-project/gsplat
ARG GSPLAT_COMMIT=2323de5905d5e90e035f792fe65bad0fedd413e7
ARG DINOV2_REPO=https://github.com/facebookresearch/dinov2
ARG DINOV2_COMMIT=7764ea0f912e53c92e82eb78a2a1631e92725fc8
RUN fetch() { \
        git init -q "$1" && cd "$1" \
        && git remote add origin "$2" \
        && if [ -n "$4" ]; then git sparse-checkout set --no-cone $4; fi \
        && for try in 1 2 3; do git fetch -q --depth 1 origin "$3" && break; sleep 10; done \
        && git checkout -q FETCH_HEAD \
        && if [ -n "$5" ]; then git submodule update -q --init --recursive --depth 1; fi \
        && rm -rf .git; \
    } \
    && fetch /src/s3d "$S3D_REPO" "$S3D_COMMIT" "/sam3d_objects/ /LICENSE" "" \
    && fetch /src/p3d "$P3D_REPO" "$P3D_COMMIT" "" "" \
    && fetch /src/gsplat "$GSPLAT_REPO" "$GSPLAT_COMMIT" "" "sub" \
    && fetch /opt/torch/hub/facebookresearch_dinov2_main "$DINOV2_REPO" "$DINOV2_COMMIT" "" "" \
    && mkdir -p /opt/sam3d \
    && cp -r /src/s3d/sam3d_objects /opt/sam3d/sam3d_objects \
    && cp /src/s3d/LICENSE /opt/sam3d/LICENSE-sam-3d-objects \
    && echo facebookresearch_dinov2 > /opt/torch/hub/trusted_list

# 2) pytorch3d + gsplat (CUDA extensions) as wheels. nvcc has the same major version as torch's
# CUDA: torch cu128 → CUDA 12.8.
# Architectures: RTX 20 (7.5), A100 (8.0), RTX 30 and 40 (8.6 code also runs on 8.9), RTX 50 (12.0).
FROM nvidia/cuda:12.8.1-devel-ubuntu24.04 AS extensions

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3.12-dev \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:python3.12-trixie-slim /usr/local/bin/uv /usr/local/bin/uv

ENV UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0 \
    TORCH_CUDA_ARCH_LIST="7.5;8.0;8.6;12.0" \
    FORCE_CUDA=1 \
    MAX_JOBS=8
RUN --mount=type=cache,target=/root/.cache/uv \
    uv venv -q -p /usr/bin/python3.12 /opt/ext \
    && uv pip install -q -p /opt/ext torch==2.8.0 \
        --index-url https://download.pytorch.org/whl/cu128 \
    && uv pip install -q -p /opt/ext setuptools wheel ninja numpy jaxtyping rich iopath fvcore

COPY --from=upstream /src/p3d /src/p3d
RUN cd /src/p3d \
    && VIRTUAL_ENV=/opt/ext PATH="/opt/ext/bin:$PATH" \
        uv build -q --wheel --no-build-isolation -p /opt/ext/bin/python -o /wheels .
COPY --from=upstream /src/gsplat /src/gsplat
RUN cd /src/gsplat \
    && VIRTUAL_ENV=/opt/ext PATH="/opt/ext/bin:$PATH" \
        uv build -q --wheel --no-build-isolation -p /opt/ext/bin/python -o /wheels .

# 3) Dependencies (uv.lock) + the extension wheels.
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

# The wheels are not in the lock file (their sources are pinned commits, their build is stage 2);
# their dependencies are in the lock.
COPY --from=extensions /wheels /wheels
RUN uv pip install -q -p /app/.venv/bin/python --no-deps /wheels/*.whl

# 4) Runtime: same Python base, no git and no compiler.
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim

# Shared libraries that open3d, pyvista and opencv load on import and the slim base lacks
# (found with ldd; no display is opened).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libgl1 libegl1 libglu1-mesa libgomp1 libx11-6 libxrender1 libxext6 libsm6 \
        libusb-1.0-0 libidn2-0 libtbb12 libglib2.0-0t64 \
    && rm -rf /var/lib/apt/lists/*

# The large layer (venv, ~14 GB) first: later small changes should not copy it again.
COPY --from=build /app /app

# LIDRA_SKIP_INIT: keeps upstream's __init__ from importing a module that does not exist.
# TORCH_HOME: the dinov2 code is in the image (torch.hub cache); torch.hub checks `trusted_list`
# on every load and tries to write it if missing: the file is ready in the image, the folder
# stays read-only.
ENV PYTHONUNBUFFERED=1 \
    PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/opt/sam3d \
    LIDRA_SKIP_INIT=true \
    TORCH_HOME=/opt/torch \
    HOME=/tmp \
    XDG_CACHE_HOME=/tmp/.cache \
    HF_HOME=/tmp/hf

COPY --from=upstream /opt/sam3d /opt/sam3d
COPY --from=upstream /opt/torch /opt/torch
WORKDIR /app

# Writes only to /tmp; weights come from the read-only mounted HF cache: non-root user.
RUN useradd --system --uid 999 --no-create-home worker
USER worker

EXPOSE 8000
ENTRYPOINT []
CMD ["python", "-m", "mshub_sam3d"]
