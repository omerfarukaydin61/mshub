"""Extracting the result zip — mshub-docs/03-contracts.md §5.

No existing file is ever overwritten: if one of the paths in the zip already exists in
`--out`, the result is extracted under `<out>/<entry>-<short-job-id>/`. A path from the zip
cannot leave the target folder.
"""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path, PurePosixPath
from typing import IO

from mshub_cli.errors import EXIT_FAILED, CliError


def short_id(job_id: str) -> str:
    """The last 8 characters of the ULID's random part."""
    return job_id[-8:].lower()


def _safe_member(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if "\\" in name or ":" in name or path.is_absolute() or ".." in path.parts:
        raise CliError(f"unsafe path in the result zip: {name!r}", "", EXIT_FAILED)
    return path


def extract(zip_file: IO[bytes], out_dir: Path, entry: str, job_id: str) -> tuple[Path, list[Path]]:
    """Extracts the zip; returns (target folder, written files)."""
    try:
        archive = zipfile.ZipFile(zip_file)
    except zipfile.BadZipFile as exc:
        raise CliError(f"the result is not a valid zip: {exc}", "", EXIT_FAILED) from exc
    with archive:
        members = [(info, _safe_member(info.filename)) for info in archive.infolist()]
        members = [(info, path) for info, path in members if not info.is_dir()]
        target = out_dir
        if any((out_dir / path).exists() for _, path in members):
            target = out_dir / f"{entry}-{short_id(job_id)}"
            if target.exists():
                raise CliError(
                    f"the target folder already exists: {target}",
                    "pass another folder with --out",
                    EXIT_FAILED,
                )
        root = target.resolve()
        written: list[Path] = []
        for info, path in members:
            dest = target / path
            if not dest.resolve().is_relative_to(root):
                raise CliError(f"unsafe path in the result zip: {info.filename!r}", "", EXIT_FAILED)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, dest.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            written.append(dest)
    return target, written
