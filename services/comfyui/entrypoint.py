"""mshub comfyui entrypoint (kararlar/0008).

1. Bağlı ComfyUI klasörü ve modeller var mı denetler.
2. `/venv`'i (adlandırılmış volume) `--system-site-packages` ile kurar: torch imajdan gelir.
3. ComfyUI'nin ve her custom node'un requirements.txt'sinin hash'i değiştiyse pip ile kurar.
   uv değil pip: uv sistem site-packages'ı kurulu saymaz, torch'u venv'e yeniden indirir.
   Kısıt dosyası torch / torchvision / torchaudio'yu imajdaki sürüme sabitler.
4. ComfyUI'yi `0.0.0.0:<port>`'ta başlatır (exec).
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
    log(f"HATA: {message}")
    sys.exit(1)


def requirement_files() -> list[Path]:
    """ComfyUI'nin kendisi + etkin custom node'lar (Manager'ın `.disabled`'ı ve gizliler hariç)."""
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
        log("venv oluşturuluyor (/venv, --system-site-packages)")
        subprocess.run(
            [sys.executable, "-m", "venv", "--system-site-packages", str(VENV)], check=True
        )
    return python


def install(python: Path, files: list[Path], digest: str) -> None:
    if STAMP.is_file() and STAMP.read_text().strip() == digest:
        log("bağımlılıklar güncel")
        return
    names = ", ".join(str(f.relative_to(COMFY)) for f in files)
    log(f"bağımlılıklar kuruluyor (ilk açılış ya da requirements değişti): {names}")
    started = time.monotonic()
    cmd = [str(python), "-m", "pip", "install", "--disable-pip-version-check",
           "--cache-dir", str(PIP_CACHE), "-c", str(CONSTRAINTS)]
    for path in files:
        cmd += ["-r", str(path)]
    result = subprocess.run(cmd, check=False)
    if result.returncode != 0:
        fail(
            "pip kurulumu başarısız (yukarıdaki çıktı). Bir custom node imajın torch'uyla "
            "çakışıyor olabilir; venv'i sıfırlamak için: mshub build comfyui --clean"
        )
    STAMP.write_text(digest + "\n")
    log(f"bağımlılıklar kuruldu: {time.monotonic() - started:.0f} sn")


def main() -> None:
    port = os.environ.get("MSHUB_WORKER_PORT") or fail("MSHUB_WORKER_PORT tanımlı değil")
    if not (COMFY / "main.py").is_file():
        fail(f"{COMFY}/main.py yok: MSHUB_MOUNT_COMFYUI_SRC ComfyUI klasörünü göstermeli")
    if not MODELS.is_dir():
        fail(f"{MODELS} yok: MSHUB_MOUNT_COMFYUI_MODELS bağlanmamış")

    python = ensure_venv()
    files = requirement_files()
    install(python, files, fingerprint(files))

    args = [str(python), "main.py", "--listen", "0.0.0.0", "--port", str(port),
            "--extra-model-paths-config", str(EXTRA_PATHS), "--disable-auto-launch"]
    log("ComfyUI başlıyor: " + " ".join(args[1:]))
    os.chdir(COMFY)
    os.execv(args[0], args)


if __name__ == "__main__":
    main()
