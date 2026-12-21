"""Katalog: `<src>/services/*/mshub.yaml` keşfi ve ağırlık varlık denetimi.

Manifestler her sorguda yeniden taranır; değişmeyen dosya (mtime aynı) yeniden okunmaz.
Geçersiz manifest kataloğu bozmaz: öğe hatasıyla birlikte `invalid` olarak durur.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from mshub_hub.errors import HubError, not_found
from mshub_hub.manifest import Manifest, ManifestError, Weight, load_manifest


@dataclass(frozen=True)
class CatalogEntry:
    name: str
    manifest: Manifest | None
    error: str | None
    mtime: float
    context: Path  # derleme bağlamı: services/<ad>


@dataclass(frozen=True)
class WeightStatus:
    weight: Weight
    present: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "repo": self.weight.repo,
            "present": self.present,
            "command": self.weight.download_command,
        }


class Catalog:
    def __init__(self, src_dir: Path, hf_cache_dir: Path) -> None:
        self.services_dir = src_dir / "services"
        self.hf_cache_dir = hf_cache_dir
        self._entries: dict[str, CatalogEntry] = {}

    def refresh(self) -> dict[str, CatalogEntry]:
        found: dict[str, CatalogEntry] = {}
        if self.services_dir.is_dir():
            for directory in sorted(self.services_dir.iterdir()):
                path = directory / "mshub.yaml"
                if not path.is_file():
                    continue
                mtime = path.stat().st_mtime
                cached = self._entries.get(directory.name)
                if cached is not None and cached.mtime == mtime:
                    found[directory.name] = cached
                    continue
                try:
                    manifest, error = load_manifest(path), None
                except ManifestError as exc:
                    manifest, error = None, str(exc)
                found[directory.name] = CatalogEntry(
                    directory.name, manifest, error, mtime, directory
                )
        self._entries = found
        return found

    def get(self, name: str) -> CatalogEntry:
        entry = self.refresh().get(name)
        if entry is None:
            raise not_found(name)
        return entry

    def manifest(self, name: str) -> Manifest:
        """Çalıştırılabilir manifest; yoksa 404, geçersizse 409."""
        entry = self.get(name)
        if entry.manifest is None:
            raise HubError(
                "invalid_manifest", entry.error or "geçersiz manifest", f"mshub info {name}"
            )
        return entry.manifest

    def weights(self, manifest: Manifest) -> list[WeightStatus]:
        return [WeightStatus(w, self._snapshot_present(w)) for w in manifest.weights]

    def _snapshot_present(self, weight: Weight) -> bool:
        """HF cache'te repo için boş olmayan bir snapshot var mı (02-kavramlar: Ağırlıklar)."""
        snapshots = self.hf_cache_dir / weight.cache_dir_name / "snapshots"
        try:
            with os.scandir(snapshots) as revisions:
                for revision in revisions:
                    if revision.is_dir():
                        with os.scandir(revision.path) as files:
                            if any(files):
                                return True
        except OSError:
            return False
        return False
