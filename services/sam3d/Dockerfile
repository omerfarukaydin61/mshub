# services/sam3d — build context: bu dizin. SAM 3D Objects (karar 0012).
# Upstream torch 2.5.1 cu121'e sabitli (sm_120 yok); burada torch 2.8.0 cu128: kaolin'in
# hazır wheel'i olan son sürüm. pytorch3d ve gsplat ayrı aşamada derlenir.

# 1) Upstream kod (git yalnız bu aşamada).
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim AS upstream

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# sam3d_objects paket olarak kurulmaz: sabit commit'ten yalnız kaynak dizini ve lisans.
# pytorch3d ve gsplat: upstream'in requirements.p3d/inference.txt'deki commit'leri.
# dinov2: koşul kodlayıcısı torch.hub ile yükler; kod imajda, çalışırken GitHub'a gidilmez.
# fetch üç kez dener: Docker Desktop'un derleme ağında DNS ara sıra cevap vermiyor.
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

# 2) pytorch3d + gsplat (CUDA eklentileri) wheel olarak. nvcc, torch'un CUDA'sıyla aynı ana
# sürümde: torch cu128 → CUDA 12.8.
# Mimariler: RTX 20 (7.5), A100 (8.0), RTX 30 ve 40 (8.6 kodu 8.9'da da çalışır), RTX 50 (12.0).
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

# 3) Bağımlılıklar (uv.lock) + eklenti wheel'leri.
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

# Wheel'ler kilit dosyasında değil (kaynakları sabit commit, derlemeleri 2. aşama);
# bağımlılıkları kilitte.
COPY --from=extensions /wheels /wheels
RUN uv pip install -q -p /app/.venv/bin/python --no-deps /wheels/*.whl

# 4) Çalışma: aynı Python tabanı, git ve derleyici yok.
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim

# open3d, pyvista ve opencv'nin içe aktarılırken yüklediği, slim tabanda olmayan paylaşımlı
# kütüphaneler (ldd ile bulundu; ekran açılmaz).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libgl1 libegl1 libglu1-mesa libgomp1 libx11-6 libxrender1 libxext6 libsm6 \
        libusb-1.0-0 libidn2-0 libtbb12 libglib2.0-0t64 \
    && rm -rf /var/lib/apt/lists/*

# Büyük katman (venv, ~14 GB) önce: sonraki küçük değişiklikler onu yeniden kopyalatmasın.
COPY --from=build /app /app

# LIDRA_SKIP_INIT: upstream __init__'i olmayan bir modülü içe aktarmasın.
# TORCH_HOME: dinov2 kodu imajda (torch.hub önbelleği); torch.hub her yüklemede
# `trusted_list`'e bakar, yoksa yazmaya çalışır: dosya imajda hazır, klasör salt-okur kalır.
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

# Yalnız /tmp'ye yazar; ağırlıklar salt-okur bağlı HF cache'ten: root dışı kullanıcı.
RUN useradd --system --uid 999 --no-create-home worker
USER worker

EXPOSE 8000
ENTRYPOINT []
CMD ["python", "-m", "mshub_sam3d"]
