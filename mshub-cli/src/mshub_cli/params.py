"""Manifest parametrelerinden `mshub run <ad>` bayrakları — mshub-docs/03-sozlesmeler.md §1, §5.

Bayrak adı parametre adıdır (`--<ad>`). Değerler burada tipine çevrilir; varsayılanları hub
doldurur, bu yüzden verilmeyen parametre gönderilmez. Son söz hub'ındır (`bad_params`).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from mshub_cli.errors import EXIT_USAGE, CliError

# Ortak bayraklar; manifest bu adları parametre olarak kullanamaz (03 §1).
COMMON_FLAGS = [
    ("--out DİZİN", "sonucun açılacağı klasör (varsayılan: bulunulan klasör)"),
    ("--keep SÜRE", "bu çalıştırmada boşta süresi, ör. 30m, 2h, never"),
    ("--evict", "VRAM yetmezse boştaki uygulamaları da durdur"),
    ("--wait", "VRAM yetmezse yer açılana kadar bekle"),
    ("--json", "iş durumunu ve açılan dosyaları JSON bas"),
    ("-h, --help", "bu yardımı göster"),
]

METAVARS = {
    "file": "DOSYA",
    "string": "METİN",
    "int": "TAMSAYI",
    "float": "SAYI",
    "floats": "SAYI",
    "json": "JSON",
}


class ParseError(CliError):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise ParseError(message, f"{self.prog} --help", EXIT_USAGE)


def _int(value: str) -> int:
    try:
        return int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"tam sayı bekleniyor, gelen {value!r}") from None


def _float(value: str) -> float:
    try:
        return float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"sayı bekleniyor, gelen {value!r}") from None


def _floats(value: str) -> list[float]:
    """`10,20,30,40` ya da boşlukla ayrı değerler; ikisi karışık da olur."""
    return [_float(part) for part in value.split(",") if part.strip()]


def _json(value: str) -> Any:
    """`@yol.json` dosyadan okur (PowerShell'de tırnaklı JSON yazmamak için)."""
    text = value
    if value.startswith("@"):
        try:
            text = Path(value[1:]).read_text(encoding="utf-8")
        except OSError as exc:
            raise argparse.ArgumentTypeError(f"dosya okunamadı: {value[1:]} ({exc})") from None
    try:
        return json.loads(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"geçerli JSON değil: {exc}") from None


def usage_flag(param: dict[str, Any]) -> str:
    name, type_ = param["name"], param["type"]
    if type_ == "bool":
        return f"--{name} / --no-{name}"
    if type_ == "enum":
        return f"--{name} {{{','.join(param['choices'])}}}"
    if type_ == "floats":
        return f"--{name} SAYI,SAYI,…"
    return f"--{name} {METAVARS[type_]}"


def build_parser(entry: dict[str, Any]) -> argparse.ArgumentParser:
    parser = _Parser(prog=f"mshub run {entry['name']}", add_help=False, allow_abbrev=False)
    for param in entry.get("params", []):
        flag, type_ = f"--{param['name']}", param["type"]
        if type_ == "bool":
            parser.add_argument(flag, action=argparse.BooleanOptionalAction, default=None)
        elif type_ == "enum":
            parser.add_argument(flag, choices=param["choices"])
        elif type_ == "floats":
            parser.add_argument(flag, type=_floats, nargs="+")
        elif type_ == "int":
            parser.add_argument(flag, type=_int)
        elif type_ == "float":
            parser.add_argument(flag, type=_float)
        elif type_ == "json":
            parser.add_argument(flag, type=_json)
        else:  # file, string
            parser.add_argument(flag)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--keep")
    parser.add_argument("--evict", action="store_true")
    parser.add_argument("--wait", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("-h", "--help", action="store_true")
    return parser


def collect(
    entry: dict[str, Any], ns: argparse.Namespace
) -> tuple[dict[str, Any], list[tuple[str, Path]]]:
    """Verilen bayraklar → (`params` JSON'u, [(parametre adı, dosya yolu)])."""
    params: dict[str, Any] = {}
    files: list[tuple[str, Path]] = []
    errors: list[str] = []
    for param in entry.get("params", []):
        name = param["name"]
        value = getattr(ns, name)
        if value is None:
            if param.get("required"):
                errors.append(f"--{name} zorunlu")
            continue
        if param["type"] == "file":
            path = Path(value)
            if not path.is_file():
                errors.append(f"--{name}: dosya yok: {value}")
                continue
            files.append((name, path))
        elif param["type"] == "floats":
            params[name] = [x for token in value for x in token]
        else:
            params[name] = value
    if errors:
        raise CliError("; ".join(errors), f"mshub run {entry['name']} --help", EXIT_USAGE)
    return params, files
