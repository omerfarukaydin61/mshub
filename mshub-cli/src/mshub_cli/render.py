"""Tables and help texts. Entry help is generated from a single markdown source: `info`,
`run <name> --help` and `docs` use the same parts."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from rich.markup import escape
from rich.table import Table

from mshub_cli.params import COMMON_FLAGS, usage_flag


def duration(seconds: float | None) -> str:
    if seconds is None:
        return "never"
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    parts = [
        f"{hours}h" if hours else "",
        f"{minutes}m" if minutes else "",
        f"{secs}s" if secs else "",
    ]
    return " ".join(p for p in parts if p)


def vram(gb: float | None) -> str:
    return "—" if not gb else f"{gb:g} GB"


def _cell(text: Any) -> str:
    """A markdown table cell; keeps text like `<name>` from being taken for an HTML tag."""
    return str(text).replace("|", "\\|").replace("<", "\\<").replace("\n", " ")


# ── catalog ──────────────────────────────────────────────────────────────────

# The hub's `availability.status` (decisions/0011): what a plain `run` / `start` does right now.
AVAILABILITY = {
    "ready": ("green", "ready"),
    "startable": ("orange1", "startable"),
    "blocked": ("red", "blocked"),
}
LEGEND = "  ".join(f"[{color}]●[/] {label}" for color, label in AVAILABILITY.values())


def availability_text(entry: dict[str, Any]) -> str:
    """`startable — stops idle sam3` (plain text; shared by markdown and tables)."""
    a = entry["availability"]
    label = AVAILABILITY[a["status"]][1]
    return f"{label} — {a['reason']}" if a.get("reason") else label


def _availability_cell(entry: dict[str, Any]) -> str:
    a = entry["availability"]
    color, label = AVAILABILITY[a["status"]]
    cell = f"[{color}]● {label}[/]"
    return f"{cell} [dim]{escape(a['reason'])}[/]" if a.get("reason") else cell


def catalog_table(entries: list[dict[str, Any]]) -> Table:
    table = Table(box=None, pad_edge=False, header_style="bold")
    for column in ("Name", "Kind", "Status", "VRAM", "Summary"):
        table.add_column(column, overflow="fold")
    for e in entries:
        status = _availability_cell(e)
        if e.get("state") == "invalid":
            error = escape(str(e.get("error", "")))
            table.add_row(e["name"], "—", status, "—", f"[red]{error}[/]")
            continue
        table.add_row(e["name"], e["kind"], status, vram(e["vram_gb"]), escape(e["summary"]))
    return table


def ps_table(data: dict[str, Any]) -> Table:
    table = Table(box=None, pad_edge=False, header_style="bold")
    for column in ("Name", "Kind", "Status", "Idle left", "VRAM", "Address"):
        table.add_column(column, overflow="fold")
    for e in data["entries"]:
        if e["state"] == "ready":
            left = "never" if e["idle_timeout"] is None else duration(e["idle_left"])
        else:
            left = "—"
        state = e["state"] if not e.get("error") else f"[red]{e['state']}: {escape(e['error'])}[/]"
        url = escape(e.get("url") or "")
        table.add_row(e["name"], e["kind"], state, left, vram(e["vram_gb"]), url)
    return table


def vram_line(data: dict[str, Any]) -> str:
    return f"VRAM: {data['vram_used_gb']:g} / {data['vram_budget_gb']:g} GB"


# ── entry help (markdown) ────────────────────────────────────────────────────


def usage(entry: dict[str, Any]) -> str:
    if entry["kind"] == "app":
        return f"mshub open {entry['name']} [--keep DURATION] [--evict] [--no-browser]"
    flags = []
    for p in entry.get("params", []):
        flag = usage_flag(p)
        flags.append(flag if p.get("required") else f"[{flag}]")
    return " ".join([f"mshub run {entry['name']}", *flags, "[--out DIR] [--keep DURATION] …"])


def params_md(entry: dict[str, Any]) -> list[str]:
    params = entry.get("params", [])
    if not params:
        return []
    lines = ["| Flag | Type | Default | Description |", "|---|---|---|---|"]
    for p in params:
        if p.get("required"):
            default = "**required**"
        elif p.get("default") is None:
            default = "—"
        else:
            default = f"`{p['default']}`"
        lines.append(
            f"| `{_cell(usage_flag(p))}` | {p['type']} | {_cell(default)} | {_cell(p.get('help', ''))} |"
        )
    return lines


def common_flags_md() -> list[str]:
    lines = ["| Flag | Description |", "|---|---|"]
    lines += [f"| `{flag}` | {text} |" for flag, text in COMMON_FLAGS]
    return lines


def examples_md(entry: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for ex in entry.get("examples", []):
        lines += [f"- {ex['help'] or ex['cmd']}", "", "  ```", f"  {ex['cmd']}", "  ```"]
    return lines


def entry_md(entry: dict[str, Any], level: int = 1) -> str:
    """The full help of an entry (`mshub info`, `mshub docs`)."""
    h = "#" * level
    if entry.get("state") == "invalid":
        return f"{h} {entry['name']}\n\n**Invalid manifest:** {entry.get('error', '')}\n"
    facts = [
        f"kind: {entry['kind']}",
        f"version: {entry['version']}",
        f"status: {availability_text(entry)}",
        f"VRAM: {vram(entry.get('vram_gb'))}",
        f"idle timeout: {duration(entry.get('idle_seconds'))}",
    ]
    if entry.get("tags"):
        facts.append("tags: " + ", ".join(entry["tags"]))
    out = [
        f"{h} {entry['name']}",
        "",
        f"**{entry['title']}** — {entry['summary']}",
        "",
        " · ".join(facts),
        "",
    ]
    if entry.get("description"):
        out += [entry["description"].strip(), ""]
    out += [f"{h}# Usage", "", "```", usage(entry), "```", ""]
    if entry.get("ui"):
        ui = entry["ui"]
        out += [f"UI: http://127.0.0.1:{ui['host_port']}{ui['path']}", ""]
    if entry.get("params"):
        out += [f"{h}# Parameters", "", *params_md(entry), ""]
    if entry.get("weights"):
        out += [f"{h}# Weights (HF cache)", ""]
        for w in entry["weights"]:
            mark = "present" if w["present"] else f"**missing** — to download: `{w['command']}`"
            out.append(f"- `{w['repo']}`: {mark}")
        out.append("")
    if entry.get("outputs"):
        out += [f"{h}# Outputs", ""]
        out += [
            f"- `{o['path']}`" + (f": {o['help']}" if o.get("help") else "")
            for o in entry["outputs"]
        ]
        out.append("")
    if entry.get("examples"):
        out += [f"{h}# Examples", "", *examples_md(entry), ""]
    return "\n".join(out)


def run_help_md(entry: dict[str, Any]) -> str:
    """`mshub run <name> --help`."""
    out = [f"# mshub run {entry['name']}", "", entry["summary"], "", "```", usage(entry), "```", ""]
    if entry.get("params"):
        out += ["## Parameters", "", *params_md(entry), ""]
    out += ["## Common flags", "", *common_flags_md(), ""]
    if entry.get("examples"):
        out += ["## Examples", "", *examples_md(entry), ""]
    out.append(f"Details: `mshub info {entry['name']}`")
    return "\n".join(out)


def docs_md(entries: list[dict[str, Any]], generated: datetime) -> str:
    """The whole catalog as one document (`mshub docs`)."""
    out = [
        "# mshub catalog",
        "",
        f"Generated by `mshub docs`: {generated:%Y-%m-%d %H:%M}. Statuses are as of that moment.",
        "",
        "| Name | Kind | Summary |",
        "|---|---|---|",
    ]
    for e in entries:
        summary = e.get("summary") or f"invalid manifest: {e.get('error', '')}"
        out.append(f"| [{e['name']}](#{e['name']}) | {e.get('kind', '—')} | {_cell(summary)} |")
    out.append("")
    for e in entries:
        out += [f'<a id="{e["name"]}"></a>', "", entry_md(e, level=2), ""]
    out += ["## Common `mshub run` flags", "", *common_flags_md(), ""]
    return "\n".join(out)
