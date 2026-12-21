"""Sonuç zip'inin açılması — mshub-docs/03-sozlesmeler.md §5.

Var olan hiçbir dosyanın üzerine yazılmaz: zip'teki yollardan biri `--out`'ta zaten varsa
sonuç `<out>/<öğe>-<kısa-iş-kimliği>/` altına açılır. Zip'ten çıkan yol hedef klasörün
dışına çıkamaz.
"""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path, PurePosixPath
from typing import IO

from mshub_cli.errors import EXIT_FAILED, CliError


def short_id(job_id: str) -> str:
    """ULID'in rastgele kısmının son 8 karakteri."""
    return job_id[-8:].lower()


def _safe_member(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if "\\" in name or ":" in name or path.is_absolute() or ".." in path.parts:
        raise CliError(f"sonuç zip'inde güvensiz yol: {name!r}", "", EXIT_FAILED)
    return path


def extract(zip_file: IO[bytes], out_dir: Path, entry: str, job_id: str) -> tuple[Path, list[Path]]:
    """Zip'i açar; (hedef klasör, yazılan dosyalar) döner."""
    try:
        archive = zipfile.ZipFile(zip_file)
    except zipfile.BadZipFile as exc:
        raise CliError(f"sonuç geçerli bir zip değil: {exc}", "", EXIT_FAILED) from exc
    with archive:
        members = [(info, _safe_member(info.filename)) for info in archive.infolist()]
        members = [(info, path) for info, path in members if not info.is_dir()]
        target = out_dir
        if any((out_dir / path).exists() for _, path in members):
            target = out_dir / f"{entry}-{short_id(job_id)}"
            if target.exists():
                raise CliError(
                    f"hedef klasör zaten var: {target}",
                    "--out ile başka bir klasör verin",
                    EXIT_FAILED,
                )
        root = target.resolve()
        written: list[Path] = []
        for info, path in members:
            dest = target / path
            if not dest.resolve().is_relative_to(root):
                raise CliError(f"sonuç zip'inde güvensiz yol: {info.filename!r}", "", EXIT_FAILED)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, dest.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            written.append(dest)
    return target, written
