"""Validating job parameters against the manifest and filling in the defaults.

The `params` sent to the worker have passed through here (03 §2: parameters arrive validated
by the hub, with their defaults filled in).
"""

from __future__ import annotations

from typing import Any

from mshub_hub.errors import HubError
from mshub_hub.manifest import Manifest, value_matches


def validate_params(manifest: Manifest, raw: dict[str, Any], files: set[str]) -> dict[str, Any]:
    """`raw`: the params JSON; `files`: the field names of the uploaded file parts."""
    errors: list[str] = []
    out: dict[str, Any] = {}
    declared = {p.name for p in manifest.params}
    file_params = {p.name for p in manifest.params if p.type == "file"}

    for name in sorted(set(raw) - declared):
        errors.append(f"unknown parameter: {name}")
    for name in sorted(files - file_params):
        errors.append(f"unknown file parameter: {name}")

    for param in manifest.params:
        if param.type == "file":
            if param.name in raw:
                errors.append(f"{param.name}: a file is uploaded as its own part, not in params")
            elif param.required and param.name not in files:
                errors.append(f"{param.name}: required file missing")
            continue
        value = raw.get(param.name)
        if value is None:
            if param.required:
                errors.append(f"{param.name}: required parameter missing")
            elif param.default is not None:
                out[param.name] = param.default
            continue
        if not value_matches(param.type, value, param.choices):
            expected = f"one of: {', '.join(param.choices)}" if param.choices else param.type
            errors.append(f"{param.name}: {value!r} is invalid ({expected})")
            continue
        out[param.name] = float(value) if param.type == "float" else value

    if errors:
        raise HubError(
            "bad_params", "; ".join(errors), f"mshub run {manifest.name} --help", status=400
        )
    return out
