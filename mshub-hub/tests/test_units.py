"""Units: config, parameter validation, catalog and ids."""

from pathlib import Path

import pytest

from mshub_hub.catalog import Catalog
from mshub_hub.config import ConfigError, Settings
from mshub_hub.errors import HubError
from mshub_hub.ids import new_id
from mshub_hub.manifest import Manifest
from mshub_hub.params import validate_params

ENV = {
    "MSHUB_HUB_PORT": "7700",
    "MSHUB_JOBS_DIR": "/app/jobs",
    "MSHUB_SRC_DIR": "/src",
    "MSHUB_HF_CACHE_DIR": "/hf/hub",
    "MSHUB_JOB_RETENTION": "24h",
    "MSHUB_VRAM_BUDGET_GB": "15",
    "MSHUB_REAP_INTERVAL": "30s",
    "MSHUB_NETWORK": "mshub",
    "MSHUB_MOUNT_HF_CACHE": "C:/Users/x/.cache/huggingface/hub",
    "MSHUB_MOUNT_EMPTY": "",
    "PATH": "/usr/bin",
}


# ── config ───────────────────────────────────────────────────────────────────


def test_settings_from_env():
    s = Settings.from_env(ENV)
    assert s.port == 7700
    assert s.job_retention_s == 24 * 3600
    assert s.reap_interval_s == 30
    assert s.vram_budget_gb == 15.0
    assert s.mounts == {"MSHUB_MOUNT_HF_CACHE": "C:/Users/x/.cache/huggingface/hub"}


def test_settings_missing_env_lists_all():
    env = {k: v for k, v in ENV.items() if k not in ("MSHUB_NETWORK", "MSHUB_HUB_PORT")}
    with pytest.raises(ConfigError, match="MSHUB_HUB_PORT, MSHUB_NETWORK"):
        Settings.from_env(env)


@pytest.mark.parametrize(
    "key,value",
    [("MSHUB_REAP_INTERVAL", "never"), ("MSHUB_JOB_RETENTION", "1d"), ("MSHUB_HUB_PORT", "x")],
)
def test_settings_invalid_values(key, value):
    with pytest.raises(ConfigError):
        Settings.from_env({**ENV, key: value})


def test_settings_retention_never():
    assert Settings.from_env({**ENV, "MSHUB_JOB_RETENTION": "never"}).job_retention_s is None


# ── params ───────────────────────────────────────────────────────────────────


def manifest(params: list[dict]) -> Manifest:
    return Manifest.model_validate(
        {
            "name": "m",
            "kind": "model",
            "version": "0.1.0",
            "title": "m",
            "summary": "m",
            "port": 8000,
            "params": params,
        }
    )


M = manifest(
    [
        {"name": "image", "type": "file", "required": True},
        {"name": "prompt", "type": "string"},
        {"name": "threshold", "type": "float", "default": 0.5},
        {"name": "steps", "type": "int", "default": 30},
        {"name": "fmt", "type": "enum", "choices": ["glb", "obj"], "default": "glb"},
        {"name": "box", "type": "floats"},
        {"name": "points", "type": "json"},
    ]
)


def test_params_defaults_filled_and_int_promoted_to_float():
    out = validate_params(M, {"prompt": "car", "threshold": 1}, {"image"})
    assert out == {"prompt": "car", "threshold": 1.0, "steps": 30, "fmt": "glb"}
    assert isinstance(out["threshold"], float)


def test_params_collects_every_error():
    with pytest.raises(HubError) as info:
        validate_params(M, {"nope": 1, "steps": "3", "fmt": "stl", "image": "x"}, {"other"})
    err = info.value
    assert err.status == 400 and err.code == "bad_params"
    for fragment in (
        "unknown parameter: nope",
        "unknown file parameter: other",
        "steps",
        "fmt",
        "image: a file is uploaded as its own part",
    ):
        assert fragment in err.message


def test_params_required_file_missing():
    with pytest.raises(HubError, match="image: required file missing"):
        validate_params(M, {}, set())


def test_params_floats_and_json():
    out = validate_params(M, {"box": [1, 2.5, 3, 4], "points": {"a": [1]}}, {"image"})
    assert out["box"] == [1, 2.5, 3, 4] and out["points"] == {"a": [1]}
    with pytest.raises(HubError):
        validate_params(M, {"box": "1,2,3,4"}, {"image"})


def test_params_bool_is_not_int():
    with pytest.raises(HubError):
        validate_params(M, {"steps": True}, {"image"})


# ── catalog ──────────────────────────────────────────────────────────────────


def test_catalog_discovers_and_reports_invalid(tree: Path):
    catalog = Catalog(tree / "src", tree / "hf")
    entries = catalog.refresh()
    assert {"echo", "big-a", "gui", "broken"} <= set(entries)
    assert entries["broken"].manifest is None and "port" in entries["broken"].error
    with pytest.raises(HubError) as info:
        catalog.manifest("broken")
    assert info.value.code == "invalid_manifest"
    with pytest.raises(HubError) as info:
        catalog.get("nope")
    assert info.value.status == 404


def test_catalog_reloads_changed_manifest(tree: Path):
    catalog = Catalog(tree / "src", tree / "hf")
    assert catalog.manifest("echo").title == "echo"
    path = tree / "src" / "services" / "echo" / "mshub.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("title: echo", "title: new"), "utf-8")
    import os

    st = path.stat()
    os.utime(path, (st.st_atime, st.st_mtime + 5))
    assert catalog.manifest("echo").title == "new"


def test_catalog_weights(tree: Path):
    catalog = Catalog(tree / "src", tree / "hf")
    status = {w.weight.repo: w.present for w in catalog.weights(catalog.manifest("weighted"))}
    assert status == {"acme/missing-model": False, "acme/present-model": True}


def test_new_id_is_sortable_and_unique():
    ids = [new_id() for _ in range(200)]
    assert len(set(ids)) == 200 and all(len(i) == 26 for i in ids)
    assert ids[0][:10] <= ids[-1][:10]
