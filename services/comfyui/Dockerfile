# services/comfyui — build context: bu dizin. Yalnız çalışma ortamı: içinde ComfyUI kodu yok;
# kod, custom node'lar ve modeller host'tan bağlanır (kararlar/0008).
FROM python:3.12-slim-trixie

# git: ComfyUI-Manager node kurar · ffmpeg: VideoHelperSuite · libgl1 + libglib2.0-0: opencv
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ffmpeg libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PIP_ROOT_USER_ACTION=ignore

# torch üçlüsü sistem Python'unda; /venv (volume) onu --system-site-packages ile görür.
# Kısıt dosyası, node gereksinimlerinin torch'u değiştirmesini engeller.
COPY requirements-image.txt /etc/mshub/requirements-image.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --disable-pip-version-check -r /etc/mshub/requirements-image.txt \
    && pip freeze | grep -E '^(torch|torchvision|torchaudio)==' > /etc/mshub/constraints.txt \
    && cat /etc/mshub/constraints.txt

COPY extra_model_paths.yaml /etc/mshub/extra_model_paths.yaml
COPY entrypoint.py /usr/local/bin/mshub-comfyui-entrypoint.py

# root olarak çalışır: kullanıcının Windows klasörü (bind mount) ve /venv volume'u
# okuma-yazma bağlanır; Manager node kurar. Port yalnız 127.0.0.1'e yayınlanır (03 §6).
EXPOSE 8188
ENTRYPOINT []
CMD ["python", "/usr/local/bin/mshub-comfyui-entrypoint.py"]
