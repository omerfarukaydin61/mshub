"""Öğe manifesti (`services/<ad>/mshub.yaml`) — mshub-docs/03-sozlesmeler.md §1.

Bu model manifest biçiminin tek doğruluk kaynağıdır; JSON Schema'sı `mshub_hub.schema`
ile `mshub-docs/semalar/manifest.schema.json`'a aktarılır.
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
# CLI'ın kendi bayrakları (03 §5): parametre adı olamaz.
RESERVED_PARAM_NAMES = {"out", "keep", "evict", "wait", "json", "help"}
# Hub'ın kendisinin verdiği env'ler: manifest ezemez.
RESERVED_ENV = {"MSHUB_WORKER_PORT"}

_UNIT = {"s": 1, "m": 60, "h": 3600}


def duration_seconds(value: str) -> int | None:
    """`90s` / `10m` / `2h` → saniye; `never` → None."""
    if value == "never":
        return None
    m = re.fullmatch(r"(\d+)([smh])", value)
    if not m:
        raise ValueError(f"geçersiz süre: {value!r} (ör. 90s, 10m, 2h, never)")
    return int(m.group(1)) * _UNIT[m.group(2)]


def _check_duration(value: str) -> str:
    duration_seconds(value)
    return value


Duration = Annotated[str, Field(pattern=DURATION), AfterValidator(_check_duration)]
ParamType = Literal["file", "string", "int", "float", "bool", "enum", "floats", "json"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Param(_Strict):
    name: str = Field(pattern=PARAM_NAME, description="CLI bayrağı --<name> olur")
    type: ParamType
    required: bool = False
    default: Any = None
    help: str = ""
    choices: list[str] | None = Field(default=None, description="yalnız type: enum")

    @field_validator("name")
    @classmethod
    def _not_reserved(cls, v: str) -> str:
        if v in RESERVED_PARAM_NAMES:
            raise ValueError(f"'{v}' CLI'ın kendi bayrağı; parametre adı olamaz")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.type == "enum" and not self.choices:
            raise ValueError(f"{self.name}: enum parametresi 'choices' ister")
        if self.type != "enum" and self.choices is not None:
            raise ValueError(f"{self.name}: 'choices' yalnız enum parametresinde olur")
        if self.default is None:
            return self
        if self.required:
            raise ValueError(f"{self.name}: zorunlu parametrenin varsayılanı olmaz")
        if self.type == "file":
            raise ValueError(f"{self.name}: file parametresinin varsayılanı olmaz")
        if not value_matches(self.type, self.default, self.choices):
            raise ValueError(
                f"{self.name}: varsayılan {self.default!r} '{self.type}' tipine uymuyor"
            )
        return self


def value_matches(type_: str, value: Any, choices: list[str] | None) -> bool:
    """Değer parametre tipine uyuyor mu — manifest varsayılanları ve hub'a gelen params için."""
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
        default=None, pattern=MOUNT_NAME, description="host yolu MSHUB_MOUNT_<NAME> env'inden"
    )
    volume: str | None = Field(
        default=None, pattern=VOLUME_NAME, description="adlandırılmış Docker volume"
    )
    target: str = Field(pattern=r"^/")
    mode: Literal["ro", "rw"] = "ro"

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        if (self.name is None) == (self.volume is None):
            raise ValueError(
                f"{self.target}: bağlama ya 'name' ya 'volume' taşır, ikisini birden değil"
            )
        return self

    @property
    def env_var(self) -> str | None:
        return f"MSHUB_MOUNT_{self.name.upper()}" if self.name else None


class Weight(_Strict):
    repo: str = Field(pattern=HF_REPO, description="Hugging Face repo kimliği")
    allow_patterns: list[str] | None = None

    @property
    def cache_dir_name(self) -> str:
        return "models--" + self.repo.replace("/", "--")

    @property
    def download_command(self) -> str:
        cmd = f"hf download {self.repo}"
        # hf'nin --include'u her desen için tekrarlanır; ardındaki çıplak değerler dosya adı sayılır.
        for pattern in self.allow_patterns or []:
            cmd += f' --include "{pattern}"'
        return cmd


class Output(_Strict):
    path: str
    help: str = ""


class Ui(_Strict):
    host_port: int = Field(ge=1024, le=65535, description="127.0.0.1'e yayınlanır")
    path: str = Field(default="/", pattern=r"^/")


class Example(_Strict):
    cmd: str
    help: str = ""


class Manifest(_Strict):
    name: str = Field(pattern=ENTRY_NAME, description="öğe dizininin adı (services/<name>/)")
    kind: Literal["model", "app"]
    version: str = Field(pattern=SEMVER, description="imaj etiketi: mshub-<name>:<version>")
    title: str
    summary: str
    description: str = ""
    tags: list[str] = []

    gpu: bool = False
    vram_gb: float = Field(default=0, ge=0)
    port: int = Field(ge=1, le=65535)
    idle_timeout: Duration | None = Field(default=None, description="vars.: model 10m, app never")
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
            raise ValueError(f"'{v}' ayrılmış bir ad")
        return v

    @field_validator("env")
    @classmethod
    def _env_keys(cls, v: dict[str, str]) -> dict[str, str]:
        for key in v:
            if not re.fullmatch(ENV_NAME, key):
                raise ValueError(f"geçersiz env adı: {key!r}")
            if key in RESERVED_ENV:
                raise ValueError(f"{key} hub tarafından verilir; manifestte olamaz")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.kind == "app":
            if self.ui is None:
                raise ValueError("uygulama (kind: app) 'ui' ister")
            if self.params:
                raise ValueError("uygulamanın parametresi olmaz (işi yok)")
        elif self.ui is not None:
            raise ValueError("'ui' yalnız uygulamalarda (kind: app) olur")
        if self.gpu and self.vram_gb <= 0:
            raise ValueError("gpu: true ise vram_gb > 0 olmalı")
        if not self.gpu and self.vram_gb != 0:
            raise ValueError("gpu: false ise vram_gb 0 olmalı")
        names = [p.name for p in self.params]
        if dup := {n for n in names if names.count(n) > 1}:
            raise ValueError(f"tekrarlanan parametre: {sorted(dup)}")
        targets = [m.target for m in self.mounts]
        if dup := {t for t in targets if targets.count(t) > 1}:
            raise ValueError(f"tekrarlanan bağlama hedefi: {sorted(dup)}")
        return self

    @property
    def idle_seconds(self) -> int | None:
        """Etkin boşta kalma süresi (saniye); None = never."""
        default = "10m" if self.kind == "model" else "never"
        return duration_seconds(self.idle_timeout or default)

    @property
    def startup_seconds(self) -> int:
        seconds = duration_seconds(self.startup_timeout)
        assert seconds is not None  # şema: startup_timeout 'never' olamaz (aşağıda denetlenir)
        return seconds

    @field_validator("startup_timeout")
    @classmethod
    def _startup_finite(cls, v: str) -> str:
        if v == "never":
            raise ValueError("startup_timeout 'never' olamaz")
        return v

    @property
    def image(self) -> str:
        return f"mshub-{self.name}:{self.version}"


class ManifestError(Exception):
    """Okunamayan ya da geçersiz manifest; mesajı kullanıcıya gösterilir."""


def load_manifest(path: Path) -> Manifest:
    """Manifesti okur ve doğrular; `name` dosyanın bulunduğu dizinin adına eşit olmalı."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ManifestError(f"{path}: okunamadı: {exc}") from exc
    if not isinstance(data, dict):
        raise ManifestError(f"{path}: YAML bir eşleme (mapping) olmalı")
    try:
        manifest = Manifest.model_validate(data)
    except ValidationError as exc:
        errors = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or '<kök>'}: {e['msg']}" for e in exc.errors()
        )
        raise ManifestError(f"{path}: {errors}") from exc
    if manifest.name != path.parent.name:
        raise ManifestError(
            f"{path}: name '{manifest.name}' dizin adına '{path.parent.name}' eşit olmalı"
        )
    return manifest


def main(argv: list[str] | None = None) -> int:
    """`python -m mshub_hub.manifest <mshub.yaml>...` — manifestleri doğrular."""
    import sys

    if hasattr(sys.stdout, "reconfigure"):  # Windows konsolu cp1252; Türkçe mesajlar için
        sys.stdout.reconfigure(encoding="utf-8")
    paths = [Path(p) for p in (sys.argv[1:] if argv is None else argv)]
    if not paths:
        print("kullanım: python -m mshub_hub.manifest <mshub.yaml>...", file=sys.stderr)
        return 2
    failed = 0
    for path in paths:
        try:
            m = load_manifest(path)
            print(f"OK    {m.name} ({m.kind} {m.version})")
        except ManifestError as exc:
            failed += 1
            print(f"HATA  {exc}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
