# services/comfyui — build context: this directory. Runtime environment only: no ComfyUI code
# inside; code, custom nodes and models are mounted from the host (decisions/0008).
FROM python:3.12-slim-trixie

# git: ComfyUI-Manager installs nodes · ffmpeg: VideoHelperSuite · libgl1 + libglib2.0-0: opencv
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ffmpeg libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PIP_ROOT_USER_ACTION=ignore

# The torch trio lives in the system Python; /venv (volume) sees it via --system-site-packages.
# The constraints file keeps node requirements from changing torch.
COPY requirements-image.txt /etc/mshub/requirements-image.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --disable-pip-version-check -r /etc/mshub/requirements-image.txt \
    && pip freeze | grep -E '^(torch|torchvision|torchaudio)==' > /etc/mshub/constraints.txt \
    && cat /etc/mshub/constraints.txt

COPY extra_model_paths.yaml /etc/mshub/extra_model_paths.yaml
COPY entrypoint.py /usr/local/bin/mshub-comfyui-entrypoint.py

# Runs as root: the user's Windows folder (bind mount) and the /venv volume are mounted
# read-write; Manager installs nodes. The port is published only on 127.0.0.1 (03 §6).
EXPOSE 8188
ENTRYPOINT []
CMD ["python", "/usr/local/bin/mshub-comfyui-entrypoint.py"]
