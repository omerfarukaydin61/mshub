"""Hub ayarları — mshub-docs/03-sozlesmeler.md §7.

Varsayılan yoktur: eksik ya da hatalı bir env açılışı hemen durdurur.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from mshub_hub.manifest import duration_seconds

MOUNT_PREFIX = "MSHUB_MOUNT_"

REQUIRED = (
    "MSHUB_HUB_PORT",
    "MSHUB_JOBS_DIR",
    "MSHUB_SRC_DIR",
    "MSHUB_HF_CACHE_DIR",
    "MSHUB_JOB_RETENTION",
    "MSHUB_VRAM_BUDGET_GB",
    "MSHUB_REAP_INTERVAL",
    "MSHUB_NETWORK",
)


class ConfigError(Exception):
    """Eksik ya da geçersiz ayar; mesajı açılışta basılır."""


@dataclass(frozen=True)
class Settings:
    port: int
    jobs_dir: Path
    src_dir: Path
    hf_cache_dir: Path
    job_retention_s: int | None  # None = never (sonuçlar silinmez)
    vram_budget_gb: float
    reap_interval_s: int
    network: str
    mounts: Mapping[str, str]  # MSHUB_MOUNT_<AD> → host yolu (Docker bind kaynağı)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Settings:
        missing = [key for key in REQUIRED if not env.get(key)]
        if missing:
            raise ConfigError(f"eksik env: {', '.join(missing)} (docker-compose.yml / .env)")
        try:
            port = int(env["MSHUB_HUB_PORT"])
            budget = float(env["MSHUB_VRAM_BUDGET_GB"])
            retention = duration_seconds(env["MSHUB_JOB_RETENTION"])
            reap = duration_seconds(env["MSHUB_REAP_INTERVAL"])
        except ValueError as exc:
            raise ConfigError(f"geçersiz env değeri: {exc}") from exc
        if reap is None or reap <= 0:
            raise ConfigError("MSHUB_REAP_INTERVAL sonlu ve > 0 olmalı (ör. 30s)")
        if budget < 0:
            raise ConfigError("MSHUB_VRAM_BUDGET_GB negatif olamaz")
        return cls(
            port=port,
            jobs_dir=Path(env["MSHUB_JOBS_DIR"]),
            src_dir=Path(env["MSHUB_SRC_DIR"]),
            hf_cache_dir=Path(env["MSHUB_HF_CACHE_DIR"]),
            job_retention_s=retention,
            vram_budget_gb=budget,
            reap_interval_s=reap,
            network=env["MSHUB_NETWORK"],
            mounts={k: v for k, v in env.items() if k.startswith(MOUNT_PREFIX) and v},
        )
