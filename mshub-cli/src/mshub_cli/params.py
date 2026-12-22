"""`mshub run <name>` flags from manifest parameters — mshub-docs/03-contracts.md §1, §5.

The flag name is the parameter name (`--<name>`). Values are converted to their type here; the
hub fills in the defaults, so a parameter that is not given is not sent. The hub has the final
say (`bad_params`).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from mshub_cli.errors import EXIT_USAGE, CliError

# Common flags; a manifest cannot use these names as parameters (03 §1).
COMMON_FLAGS = [
    ("--out DIR", "folder to extract the result into (default: the current folder)"),
    ("--keep DURATION", "idle timeout for this run, e.g. 30m, 2h, never"),
    ("--evict", "if VRAM is short, also stop idle apps"),
    ("--wait", "if VRAM is short, wait until there is room"),
    ("--json", "print the job status and the extracted files as JSON"),
    ("-h, --help", "show this help"),
]

METAVARS = {
    "file": "FILE",
    "string": "TEXT",
    "int": "INT",
    "float": "NUMBER",
    "floats": "NUMBER",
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
        raise argparse.ArgumentTypeError(f"expected an integer, got {value!r}") from None


def _float(value: str) -> float:
    try:
        return float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected a number, got {value!r}") from None


def _floats(value: str) -> list[float]:
    """`10,20,30,40` or space-separated values; the two can be mixed."""
    return [_float(part) for part in value.split(",") if part.strip()]


def _json(value: str) -> Any:
    """`@path.json` reads from a file (avoids typing quoted JSON in PowerShell)."""
    text = value
    if value.startswith("@"):
        try:
            text = Path(value[1:]).read_text(encoding="utf-8")
        except OSError as exc:
            raise argparse.ArgumentTypeError(f"cannot read file: {value[1:]} ({exc})") from None
    try:
        return json.loads(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"not valid JSON: {exc}") from None


def usage_flag(param: dict[str, Any]) -> str:
    name, type_ = param["name"], param["type"]
    if type_ == "bool":
        return f"--{name} / --no-{name}"
    if type_ == "enum":
        return f"--{name} {{{','.join(param['choices'])}}}"
    if type_ == "floats":
        return f"--{name} NUMBER,NUMBER,…"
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
    """The given flags → (`params` JSON, [(parameter name, file path)])."""
    params: dict[str, Any] = {}
    files: list[tuple[str, Path]] = []
    errors: list[str] = []
    for param in entry.get("params", []):
        name = param["name"]
        value = getattr(ns, name)
        if value is None:
            if param.get("required"):
                errors.append(f"--{name} is required")
            continue
        if param["type"] == "file":
            path = Path(value)
            if not path.is_file():
                errors.append(f"--{name}: file not found: {value}")
                continue
            files.append((name, path))
        elif param["type"] == "floats":
            params[name] = [x for token in value for x in token]
        else:
            params[name] = value
    if errors:
        raise CliError("; ".join(errors), f"mshub run {entry['name']} --help", EXIT_USAGE)
    return params, files
