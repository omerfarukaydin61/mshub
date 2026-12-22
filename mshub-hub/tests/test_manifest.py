import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from mshub_hub.manifest import Manifest, ManifestError, duration_seconds, load_manifest, main

MODEL = {
    "name": "sam3",
    "kind": "model",
    "version": "0.1.0",
    "title": "SAM 3",
    "summary": "segmentation",
    "gpu": True,
    "vram_gb": 8,
    "port": 8000,
    "weights": [{"repo": "facebook/sam3"}],
    "mounts": [{"name": "hf_cache", "target": "/hf/hub", "mode": "ro"}],
    "env": {"HF_HUB_OFFLINE": "1"},
    "params": [
        {"name": "image", "type": "file", "required": True},
        {"name": "prompt", "type": "string"},
        {"name": "threshold", "type": "float", "default": 0.5},
        {"name": "box", "type": "floats"},
        {"name": "mode", "type": "enum", "choices": ["fast", "best"], "default": "fast"},
    ],
}
APP = {
    "name": "comfyui",
    "kind": "app",
    "version": "0.1.0",
    "title": "ComfyUI",
    "summary": "user interface",
    "gpu": True,
    "vram_gb": 14,
    "port": 8188,
    "ui": {"host_port": 8188},
    "mounts": [
        {"name": "comfyui_src", "target": "/opt/ComfyUI", "mode": "rw"},
        {"volume": "mshub-comfyui-venv", "target": "/venv", "mode": "rw"},
    ],
}


def with_(base: dict, **changes) -> dict:
    return {**base, **changes}


def test_valid_model_defaults_and_helpers():
    m = Manifest.model_validate(MODEL)
    assert m.image == "mshub-sam3:0.1.0"
    assert m.idle_seconds == 600  # model default is 10m
    assert m.startup_seconds == 300
    assert m.mounts[0].env_var == "MSHUB_MOUNT_HF_CACHE"
    assert m.weights[0].cache_dir_name == "models--facebook--sam3"
    assert m.weights[0].download_command == "hf download facebook/sam3"


def test_valid_app_never_idles_by_default():
    m = Manifest.model_validate(APP)
    assert m.idle_seconds is None
    assert m.ui.path == "/"
    assert m.mounts[1].env_var is None


def test_download_command_with_patterns():
    m = Manifest.model_validate(
        with_(MODEL, weights=[{"repo": "tencent/Hunyuan3D-2", "allow_patterns": ["dit/*"]}])
    )
    assert m.weights[0].download_command == 'hf download tencent/Hunyuan3D-2 --include "dit/*"'


def test_download_command_repeats_include_per_pattern():
    m = Manifest.model_validate(
        with_(MODEL, weights=[{"repo": "tencent/Hunyuan3D-2", "allow_patterns": ["a/*", "b/*"]}])
    )
    assert m.weights[0].download_command == (
        'hf download tencent/Hunyuan3D-2 --include "a/*" --include "b/*"'
    )


@pytest.mark.parametrize(
    ("value", "seconds"), [("90s", 90), ("10m", 600), ("2h", 7200), ("never", None)]
)
def test_durations(value, seconds):
    assert duration_seconds(value) == seconds


@pytest.mark.parametrize(
    ("changes", "fragment"),
    [
        ({"name": "Sam3"}, "name"),
        ({"name": "hub"}, "reserved"),
        ({"version": "1.0"}, "version"),
        ({"idle_timeout": "10 min"}, "idle_timeout"),
        ({"startup_timeout": "never"}, "never"),
        ({"gpu": True, "vram_gb": 0}, "vram_gb > 0"),
        ({"gpu": False, "vram_gb": 4}, "vram_gb 0"),
        ({"ui": {"host_port": 8000}}, "only allowed on apps"),
        ({"surprise": 1}, "surprise"),
        ({"env": {"MSHUB_WORKER_PORT": "1"}}, "set by the hub"),
        ({"env": {"lower": "1"}}, "env name"),
        ({"weights": [{"repo": "no-slash"}]}, "repo"),
        ({"params": [{"name": "out", "type": "string"}]}, "the CLI's own flags"),
        ({"params": [{"name": "x", "type": "enum"}]}, "choices"),
        ({"params": [{"name": "x", "type": "int", "choices": ["a"]}]}, "only allowed on enum"),
        ({"params": [{"name": "x", "type": "file", "default": "a.jpg"}]}, "a file parameter"),
        ({"params": [{"name": "x", "type": "int", "required": True, "default": 1}]}, "a required"),
        ({"params": [{"name": "x", "type": "int", "default": "1"}]}, "match type"),
        ({"params": [{"name": "x", "type": "bool", "default": 1}]}, "match type"),
        ({"params": [{"name": "x", "type": "enum", "choices": ["a"], "default": "b"}]}, "match"),
        (
            {"params": [{"name": "x", "type": "string"}, {"name": "x", "type": "int"}]},
            "duplicate",
        ),
        ({"mounts": [{"target": "/a"}]}, "either 'name' or 'volume'"),
        ({"mounts": [{"name": "a", "volume": "v", "target": "/a"}]}, "either 'name' or 'volume'"),
        ({"mounts": [{"name": "a", "target": "relative"}]}, "target"),
    ],
)
def test_invalid_model(changes, fragment):
    with pytest.raises(ValidationError) as exc:
        Manifest.model_validate(with_(MODEL, **changes))
    assert fragment in str(exc.value)


def test_app_requires_ui_and_no_params():
    without_ui = {k: v for k, v in APP.items() if k != "ui"}
    with pytest.raises(ValidationError, match="requires 'ui'"):
        Manifest.model_validate(without_ui)
    with pytest.raises(ValidationError, match="cannot have parameters"):
        Manifest.model_validate(with_(APP, params=[{"name": "x", "type": "string"}]))


def write(tmp_path: Path, dirname: str, data) -> Path:
    d = tmp_path / dirname
    d.mkdir()
    p = d / "mshub.yaml"
    p.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return p


def test_load_manifest_ok(tmp_path):
    assert load_manifest(write(tmp_path, "sam3", MODEL)).name == "sam3"


def test_load_manifest_name_must_match_dir(tmp_path):
    with pytest.raises(ManifestError, match="directory name 'other'"):
        load_manifest(write(tmp_path, "other", MODEL))


def test_load_manifest_bad_yaml_and_not_mapping(tmp_path):
    with pytest.raises(ManifestError, match="cannot read"):
        load_manifest(write(tmp_path, "a", "name: [unclosed"))
    with pytest.raises(ManifestError, match="must be a mapping"):
        load_manifest(write(tmp_path, "b", "- just\n- a list\n"))


def test_load_manifest_reports_field_path(tmp_path):
    bad = with_(MODEL, params=[{"name": "x", "type": "nope"}])
    with pytest.raises(ManifestError, match=r"params\.0\.type"):
        load_manifest(write(tmp_path, "sam3", bad))


def test_validate_cli_exit_codes(tmp_path, capsys):
    good = write(tmp_path, "sam3", MODEL)
    bad = write(tmp_path, "x", with_(MODEL, name="x", kind="nope"))
    assert main([str(good)]) == 0
    assert main([str(good), str(bad)]) == 1
    assert main([]) == 2
    out = capsys.readouterr().out
    assert "OK    sam3 (model 0.1.0)" in out and "ERROR" in out
