"""İş parametrelerinin manifeste karşı doğrulanması ve varsayılanların doldurulması.

Worker'a giden `params` buradan geçmiştir (03 §2: "parametreler hub tarafından doğrulanmış
ve varsayılanları doldurulmuş gelir").
"""

from __future__ import annotations

from typing import Any

from mshub_hub.errors import HubError
from mshub_hub.manifest import Manifest, value_matches


def validate_params(manifest: Manifest, raw: dict[str, Any], files: set[str]) -> dict[str, Any]:
    """`raw`: params JSON'u; `files`: yüklenen dosya parçalarının alan adları."""
    errors: list[str] = []
    out: dict[str, Any] = {}
    declared = {p.name for p in manifest.params}
    file_params = {p.name for p in manifest.params if p.type == "file"}

    for name in sorted(set(raw) - declared):
        errors.append(f"bilinmeyen parametre: {name}")
    for name in sorted(files - file_params):
        errors.append(f"bilinmeyen dosya parametresi: {name}")

    for param in manifest.params:
        if param.type == "file":
            if param.name in raw:
                errors.append(f"{param.name}: dosya params'ta değil, ayrı parça olarak yüklenir")
            elif param.required and param.name not in files:
                errors.append(f"{param.name}: zorunlu dosya eksik")
            continue
        value = raw.get(param.name)
        if value is None:
            if param.required:
                errors.append(f"{param.name}: zorunlu parametre eksik")
            elif param.default is not None:
                out[param.name] = param.default
            continue
        if not value_matches(param.type, value, param.choices):
            expected = (
                f"şunlardan biri: {', '.join(param.choices)}" if param.choices else param.type
            )
            errors.append(f"{param.name}: {value!r} geçersiz ({expected})")
            continue
        out[param.name] = float(value) if param.type == "float" else value

    if errors:
        raise HubError(
            "bad_params", "; ".join(errors), f"mshub run {manifest.name} --help", status=400
        )
    return out
