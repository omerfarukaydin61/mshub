"""Hub settings — mshub-docs/03-contracts.md §7.

There are no defaults: a missing or invalid env variable stops startup immediately.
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
    """A missing or invalid setting; its message is printed at startup."""


@dataclass(frozen=True)
class Settings:
    port: int
    jobs_dir: Path
    src_dir: Path
    hf_cache_dir: Path
    job_retention_s: int | None  # None = never (results are not deleted)
    vram_budget_gb: float
    reap_interval_s: int
    network: str
    mounts: Mapping[str, str]  # MSHUB_MOUNT_<NAME> → host path (Docker bind source)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Settings:
        missing = [key for key in REQUIRED if not env.get(key)]
        if missing:
            raise ConfigError(f"missing env: {', '.join(missing)} (docker-compose.yml / .env)")
        try:
            port = int(env["MSHUB_HUB_PORT"])
            budget = float(env["MSHUB_VRAM_BUDGET_GB"])
            retention = duration_seconds(env["MSHUB_JOB_RETENTION"])
            reap = duration_seconds(env["MSHUB_REAP_INTERVAL"])
        except ValueError as exc:
            raise ConfigError(f"invalid env value: {exc}") from exc
        if reap is None or reap <= 0:
            raise ConfigError("MSHUB_REAP_INTERVAL must be finite and > 0 (e.g. 30s)")
        if budget < 0:
            raise ConfigError("MSHUB_VRAM_BUDGET_GB cannot be negative")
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
