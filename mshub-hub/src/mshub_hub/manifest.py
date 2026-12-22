"""Entry manifest (`services/<name>/mshub.yaml`) — mshub-docs/03-contracts.md §1.

This model is the single source of truth for the manifest format; `mshub_hub.schema` exports
its JSON Schema to `mshub-docs/schemas/manifest.schema.json`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import yaml
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

ENTRY_NAME = r"^[a-z][a-z0-9-]*$"
PARAM_NAME = r"^[a-z][a-z0-9_]*$"
MOUNT_NAME = r"^[a-z][a-z0-9_]*$"
VOLUME_NAME = r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$"
ENV_NAME = r"^[A-Z_][A-Z0-9_]*$"
HF_REPO = r"^[A-Za-z0-9][\w.-]*/[\w.-]+$"
SEMVER = r"^\d+\.\d+\.\d+$"
DURATION = r"^(\d+[smh]|never)$"

RESERVED_ENTRY_NAMES = {"hub"}
# The CLI's own flags (03 §5): not allowed as parameter names.
RESERVED_PARAM_NAMES = {"out", "keep", "evict", "wait", "json", "help"}
# Env variables the hub itself sets: a manifest cannot override them.
RESERVED_ENV = {"MSHUB_WORKER_PORT"}

_UNIT = {"s": 1, "m": 60, "h": 3600}


def duration_seconds(value: str) -> int | None:
    """`90s` / `10m` / `2h` → seconds; `never` → None."""
    if value == "never":
        return None
    m = re.fullmatch(r"(\d+)([smh])", value)
    if not m:
        raise ValueError(f"invalid duration: {value!r} (e.g. 90s, 10m, 2h, never)")
    return int(m.group(1)) * _UNIT[m.group(2)]


def _check_duration(value: str) -> str:
    duration_seconds(value)
    return value


Duration = Annotated[str, Field(pattern=DURATION), AfterValidator(_check_duration)]
ParamType = Literal["file", "string", "int", "float", "bool", "enum", "floats", "json"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Param(_Strict):
    name: str = Field(pattern=PARAM_NAME, description="becomes the CLI flag --<name>")
    type: ParamType
    required: bool = False
    default: Any = None
    help: str = ""
    choices: list[str] | None = Field(default=None, description="only for type: enum")

    @field_validator("name")
    @classmethod
    def _not_reserved(cls, v: str) -> str:
        if v in RESERVED_PARAM_NAMES:
            raise ValueError(f"'{v}' is one of the CLI's own flags; it cannot be a parameter name")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.type == "enum" and not self.choices:
            raise ValueError(f"{self.name}: an enum parameter requires 'choices'")
        if self.type != "enum" and self.choices is not None:
            raise ValueError(f"{self.name}: 'choices' is only allowed on enum parameters")
        if self.default is None:
            return self
        if self.required:
            raise ValueError(f"{self.name}: a required parameter cannot have a default")
        if self.type == "file":
            raise ValueError(f"{self.name}: a file parameter cannot have a default")
        if not value_matches(self.type, self.default, self.choices):
            raise ValueError(
                f"{self.name}: default {self.default!r} does not match type '{self.type}'"
            )
        return self


def value_matches(type_: str, value: Any, choices: list[str] | None) -> bool:
    """Whether a value matches the parameter type — for manifest defaults and incoming params."""
    match type_:
        case "string":
            return isinstance(value, str)
        case "int":
            return isinstance(value, int) and not isinstance(value, bool)
        case "float":
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        case "bool":
            return isinstance(value, bool)
        case "enum":
            return value in (choices or [])
        case "floats":
            return isinstance(value, list) and all(
                isinstance(x, (int, float)) and not isinstance(x, bool) for x in value
            )
        case "json":
            return True
    return False


class Mount(_Strict):
    name: str | None = Field(
        default=None,
        pattern=MOUNT_NAME,
        description="host path from the MSHUB_MOUNT_<NAME> env variable",
    )
    volume: str | None = Field(default=None, pattern=VOLUME_NAME, description="named Docker volume")
    target: str = Field(pattern=r"^/")
    mode: Literal["ro", "rw"] = "ro"

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        if (self.name is None) == (self.volume is None):
            raise ValueError(f"{self.target}: a mount takes either 'name' or 'volume', not both")
        return self

    @property
    def env_var(self) -> str | None:
        return f"MSHUB_MOUNT_{self.name.upper()}" if self.name else None


class Weight(_Strict):
    repo: str = Field(pattern=HF_REPO, description="Hugging Face repo id")
    allow_patterns: list[str] | None = None

    @property
    def cache_dir_name(self) -> str:
        return "models--" + self.repo.replace("/", "--")

    @property
    def download_command(self) -> str:
        cmd = f"hf download {self.repo}"
        # hf's --include is repeated per pattern; bare values after it are taken as file names.
        for pattern in self.allow_patterns or []:
            cmd += f' --include "{pattern}"'
        return cmd


class Output(_Strict):
    path: str
    help: str = ""


class Ui(_Strict):
    host_port: int = Field(ge=1024, le=65535, description="published to 127.0.0.1")
    path: str = Field(default="/", pattern=r"^/")


class Example(_Strict):
    cmd: str
    help: str = ""


class Manifest(_Strict):
    name: str = Field(
        pattern=ENTRY_NAME, description="name of the entry directory (services/<name>/)"
    )
    kind: Literal["model", "app"]
    version: str = Field(pattern=SEMVER, description="image tag: mshub-<name>:<version>")
    title: str
    summary: str
    description: str = ""
    tags: list[str] = []

    gpu: bool = False
    vram_gb: float = Field(default=0, ge=0)
    port: int = Field(ge=1, le=65535)
    idle_timeout: Duration | None = Field(default=None, description="default: model 10m, app never")
    startup_timeout: Duration = "5m"

    weights: list[Weight] = []
    mounts: list[Mount] = []
    env: dict[str, str] = {}
    params: list[Param] = []
    outputs: list[Output] = []
    ui: Ui | None = None
    examples: list[Example] = []

    @field_validator("name")
    @classmethod
    def _not_reserved(cls, v: str) -> str:
        if v in RESERVED_ENTRY_NAMES:
            raise ValueError(f"'{v}' is a reserved name")
        return v

    @field_validator("env")
    @classmethod
    def _env_keys(cls, v: dict[str, str]) -> dict[str, str]:
        for key in v:
            if not re.fullmatch(ENV_NAME, key):
                raise ValueError(f"invalid env name: {key!r}")
            if key in RESERVED_ENV:
                raise ValueError(f"{key} is set by the hub; it cannot be in a manifest")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.kind == "app":
            if self.ui is None:
                raise ValueError("an app (kind: app) requires 'ui'")
            if self.params:
                raise ValueError("an app cannot have parameters (it takes no jobs)")
        elif self.ui is not None:
            raise ValueError("'ui' is only allowed on apps (kind: app)")
        if self.gpu and self.vram_gb <= 0:
            raise ValueError("gpu: true requires vram_gb > 0")
        if not self.gpu and self.vram_gb != 0:
            raise ValueError("gpu: false requires vram_gb 0")
        names = [p.name for p in self.params]
        if dup := {n for n in names if names.count(n) > 1}:
            raise ValueError(f"duplicate parameter: {sorted(dup)}")
        targets = [m.target for m in self.mounts]
        if dup := {t for t in targets if targets.count(t) > 1}:
            raise ValueError(f"duplicate mount target: {sorted(dup)}")
        return self

    @property
    def idle_seconds(self) -> int | None:
        """Effective idle timeout (seconds); None = never."""
        default = "10m" if self.kind == "model" else "never"
        return duration_seconds(self.idle_timeout or default)

    @property
    def startup_seconds(self) -> int:
        seconds = duration_seconds(self.startup_timeout)
        assert seconds is not None  # schema: startup_timeout cannot be 'never' (checked below)
        return seconds

    @field_validator("startup_timeout")
    @classmethod
    def _startup_finite(cls, v: str) -> str:
        if v == "never":
            raise ValueError("startup_timeout cannot be 'never'")
        return v

    @property
    def image(self) -> str:
        return f"mshub-{self.name}:{self.version}"


class ManifestError(Exception):
    """An unreadable or invalid manifest; its message is shown to the user."""


def load_manifest(path: Path) -> Manifest:
    """Reads and validates a manifest; `name` must equal the name of the file's directory."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ManifestError(f"{path}: cannot read: {exc}") from exc
    if not isinstance(data, dict):
        raise ManifestError(f"{path}: the YAML must be a mapping")
    try:
        manifest = Manifest.model_validate(data)
    except ValidationError as exc:
        errors = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or '<root>'}: {e['msg']}" for e in exc.errors()
        )
        raise ManifestError(f"{path}: {errors}") from exc
    if manifest.name != path.parent.name:
        raise ManifestError(
            f"{path}: name '{manifest.name}' must equal the directory name '{path.parent.name}'"
        )
    return manifest


def main(argv: list[str] | None = None) -> int:
    """`python -m mshub_hub.manifest <mshub.yaml>...` — validates manifests."""
    import sys

    if hasattr(sys.stdout, "reconfigure"):  # Windows console is cp1252; for non-ASCII text
        sys.stdout.reconfigure(encoding="utf-8")
    paths = [Path(p) for p in (sys.argv[1:] if argv is None else argv)]
    if not paths:
        print("usage: python -m mshub_hub.manifest <mshub.yaml>...", file=sys.stderr)
        return 2
    failed = 0
    for path in paths:
        try:
            m = load_manifest(path)
            print(f"OK    {m.name} ({m.kind} {m.version})")
        except ManifestError as exc:
            failed += 1
            print(f"ERROR {exc}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
