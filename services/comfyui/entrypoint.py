"""mshub comfyui entrypoint (decisions/0008).

1. Checks that the mounted ComfyUI folder and the models are there.
2. Creates `/venv` (a named volume) with `--system-site-packages`: torch comes from the image.
3. Installs with pip if the hash of the requirements.txt of ComfyUI and of every custom node
   has changed. pip, not uv: uv does not count the system site-packages as installed and would
   download torch into the venv again. The constraints file pins torch / torchvision /
   torchaudio to the versions in the image.
4. Starts ComfyUI on `0.0.0.0:<port>` (exec).
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

COMFY = Path("/opt/ComfyUI")
MODELS = Path("/models")
VENV = Path("/venv")
CONSTRAINTS = Path("/etc/mshub/constraints.txt")
EXTRA_PATHS = Path("/etc/mshub/extra_model_paths.yaml")
STAMP = VENV / ".mshub-requirements.sha256"
PIP_CACHE = VENV / ".pip-cache"


def log(message: str) -> None:
    print(f"[mshub-comfyui] {message}", flush=True)


def fail(message: str) -> None:
    log(f"ERROR: {message}")
    sys.exit(1)


def requirement_files() -> list[Path]:
    """ComfyUI itself + enabled custom nodes (without Manager's `.disabled` and hidden ones)."""
    files = [COMFY / "requirements.txt"]
    nodes = COMFY / "custom_nodes"
    for node in sorted(nodes.iterdir(), key=lambda p: p.name):
        if node.is_dir() and not node.name.startswith((".", "__")):
            req = node / "requirements.txt"
            if req.is_file():
                files.append(req)
    return files


def fingerprint(files: list[Path]) -> str:
    digest = hashlib.sha256()
    digest.update(sys.version.encode())
    digest.update(CONSTRAINTS.read_bytes())
    for path in files:
        digest.update(str(path.relative_to(COMFY)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def ensure_venv() -> Path:
    python = VENV / "bin" / "python"
    if not python.exists():
        log("creating venv (/venv, --system-site-packages)")
        subprocess.run(
            [sys.executable, "-m", "venv", "--system-site-packages", str(VENV)], check=True
        )
    return python


def install(python: Path, files: list[Path], digest: str) -> None:
    if STAMP.is_file() and STAMP.read_text().strip() == digest:
        log("dependencies are up to date")
        return
    names = ", ".join(str(f.relative_to(COMFY)) for f in files)
    log(f"installing dependencies (first start or requirements changed): {names}")
    started = time.monotonic()
    cmd = [str(python), "-m", "pip", "install", "--disable-pip-version-check",
           "--cache-dir", str(PIP_CACHE), "-c", str(CONSTRAINTS)]
    for path in files:
        cmd += ["-r", str(path)]
    result = subprocess.run(cmd, check=False)
    if result.returncode != 0:
        fail(
            "pip install failed (output above). A custom node may conflict with the image's "
            "torch; to reset the venv: mshub build comfyui --clean"
        )
    STAMP.write_text(digest + "\n")
    log(f"dependencies installed: {time.monotonic() - started:.0f} s")


def main() -> None:
    port = os.environ.get("MSHUB_WORKER_PORT") or fail("MSHUB_WORKER_PORT is not set")
    if not (COMFY / "main.py").is_file():
        fail(f"{COMFY}/main.py missing: MSHUB_MOUNT_COMFYUI_SRC must point to the ComfyUI folder")
    if not MODELS.is_dir():
        fail(f"{MODELS} missing: MSHUB_MOUNT_COMFYUI_MODELS is not mounted")

    python = ensure_venv()
    files = requirement_files()
    install(python, files, fingerprint(files))

    args = [str(python), "main.py", "--listen", "0.0.0.0", "--port", str(port),
            "--extra-model-paths-config", str(EXTRA_PATHS), "--disable-auto-launch"]
    log("starting ComfyUI: " + " ".join(args[1:]))
    os.chdir(COMFY)
    os.execv(args[0], args)


if __name__ == "__main__":
    main()
