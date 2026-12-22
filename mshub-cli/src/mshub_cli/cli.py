"""The `mshub` command — mshub-docs/03-contracts.md §5.

The hub address comes from `MSHUB_URL` (no default). Progress and errors go to stderr, results
to stdout, so `--json` output stays clean.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
import webbrowser
from collections.abc import Callable, Mapping
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx2
from rich.console import Console
from rich.markdown import Markdown
from rich.markup import escape
from rich.text import Text

from mshub_cli import __version__
from mshub_cli.client import HubClient
from mshub_cli.errors import (
    EXIT_FAILED,
    EXIT_INTERRUPTED,
    EXIT_OK,
    EXIT_USAGE,
    CliError,
    from_error_object,
)
from mshub_cli.output import extract
from mshub_cli.params import build_parser, collect
from mshub_cli.render import (
    LEGEND,
    catalog_table,
    common_flags_md,
    docs_md,
    entry_md,
    ps_table,
    run_help_md,
    vram_line,
)

TERMINAL = {"done", "error", "cancelled"}
FIRST_POLL_S = 0.02
POLL_GROWTH = 1.2


@dataclass
class Ctx:
    client: HubClient
    out: Console
    err: Console
    browser: Callable[[str], Any]
    poll_s: float
    sleep: Callable[[float], None]


# ── helpers ──────────────────────────────────────────────────────────────────


def _shown(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve())) or "."
    except ValueError:
        return str(path)


def _absolute(path: Path) -> str:
    """Paths for `--json`: absolute, `/`-separated (both PowerShell and Git Bash open them)."""
    return path.resolve().as_posix()


def _entry(ctx: Ctx, name: str) -> dict[str, Any]:
    entry = ctx.client.get(f"/api/catalog/{name}")
    if entry.get("state") == "invalid":
        raise CliError(
            f"{name}: invalid manifest: {entry.get('error', '')}", f"services/{name}/mshub.yaml"
        )
    return entry


def _job_failure(job: dict[str, Any]) -> CliError:
    if job["state"] == "cancelled":
        return CliError("job cancelled", "", EXIT_FAILED)
    return from_error_object(job.get("error"), EXIT_FAILED)


def wait_job(ctx: Ctx, job_id: str, label: str) -> dict[str, Any]:
    """Polls until the job finishes; Ctrl+C cancels a queued job.

    The interval starts at 20 ms, grows 1.2x on every poll and stops at `poll_s`: a job on a
    warm model takes ~0.2 s, and a fixed 250 ms interval would wait idly after it finished.
    """
    started = time.monotonic()
    delay = min(FIRST_POLL_S, ctx.poll_s)
    # Without a terminal (pipe, agent) no spinner is drawn: one line is printed per state change.
    # Build lines are not printed; only the transition to building.
    lines = not ctx.err.is_terminal
    last: tuple[str, str] | None = None
    try:
        with ctx.err.status(Text(f"{label}: submitted")) as status:
            while True:
                job = ctx.client.get(f"/api/jobs/{job_id}")
                if job["state"] in TERMINAL:
                    return job
                message = f" — {job['message']}" if job.get("message") else ""
                elapsed = time.monotonic() - started
                text = f"{label}: {job['state']}{message} ({elapsed:.0f} s)"
                status.update(Text(text))
                key = (job["state"], "" if job["state"] == "building" else message)
                if lines and key != last:
                    ctx.err.print(Text(text))
                    last = key
                ctx.sleep(delay)
                delay = min(delay * POLL_GROWTH, ctx.poll_s)
    except KeyboardInterrupt:
        try:
            ctx.client.request("DELETE", f"/api/jobs/{job_id}")
        except CliError as exc:
            if exc.code == "job_running":
                raise CliError(
                    f"the job is still running on the hub ({job_id}); a running job cannot be stopped",
                    "the hub deletes its result when the retention period ends",
                    EXIT_INTERRUPTED,
                ) from None
            raise
        raise CliError(f"job cancelled ({job_id})", "", EXIT_INTERRUPTED) from None


def _build(ctx: Ctx, name: str, clean: bool) -> None:
    params = {"clean": "true"} if clean else None
    job_id = ctx.client.post(f"/api/entries/{name}/build", params=params)["job_id"]
    job = wait_job(ctx, job_id, f"building {name}")
    if job["state"] != "done":
        raise _job_failure(job)
    ctx.err.print(f"[green]built:[/] {escape(name)}")


# ── commands ─────────────────────────────────────────────────────────────────


def cmd_ls(ctx: Ctx, tag: str | None, hint: bool = False) -> int:
    """`hint`: bare `mshub` — a command hint below the table."""
    entries = sorted(ctx.client.get("/api/catalog"), key=lambda e: e["name"])
    if tag:
        entries = [e for e in entries if tag in e.get("tags", [])]
    if not entries:
        ctx.err.print("no matching entries" if tag else "the catalog is empty")
        return EXIT_OK
    ctx.out.print(catalog_table(entries))
    ctx.out.print()
    ctx.out.print(f"{LEGEND}   [dim]{vram_line(ctx.client.get('/api/ps'))}[/]")
    if hint:
        ctx.out.print(
            "[dim]commands: mshub --help · help for an entry: mshub info <name> · "
            "whole catalog: mshub docs[/]"
        )
    return EXIT_OK


def cmd_info(ctx: Ctx, name: str) -> int:
    ctx.out.print(Markdown(entry_md(_entry(ctx, name))))
    return EXIT_OK


def cmd_run(ctx: Ctx, argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        text = [
            "# mshub run",
            "",
            "```",
            "mshub run <name> [--<param> VALUE …] [--out DIR] [--keep DURATION] [--evict] [--wait] [--json]",
            "```",
            "",
            "An entry's parameters: `mshub run <name> --help`. Entries: `mshub ls`.",
            "",
            "## Common flags",
            "",
            *common_flags_md(),
        ]
        ctx.out.print(Markdown("\n".join(text)))
        return EXIT_OK if argv else EXIT_USAGE
    name, rest = argv[0], argv[1:]
    if name.startswith("-"):
        raise CliError(f"expected an entry name, got {name!r}", "mshub run <name> --help")
    entry = _entry(ctx, name)
    if entry["kind"] == "app":
        raise CliError(f"{name} is an app; it takes no jobs", f"mshub open {name}")
    ns = build_parser(entry).parse_args(rest)
    if ns.help:
        ctx.out.print(Markdown(run_help_md(entry)))
        return EXIT_OK
    params, files = collect(entry, ns)
    out_dir: Path = ns.out or Path.cwd()

    data = {"entry": name, "params": json.dumps(params)}
    if ns.keep:
        data["keep"] = ns.keep
    if ns.evict:
        data["evict"] = "true"
    if ns.wait:
        data["wait"] = "true"
    started = time.monotonic()
    with ExitStack() as stack:
        parts = [
            (pname, (path.name, stack.enter_context(path.open("rb")))) for pname, path in files
        ]
        job_id = ctx.client.post("/api/jobs", data=data, files=parts or None, long=True)["job_id"]
    job = wait_job(ctx, job_id, name)

    if job["state"] != "done":
        if ns.json:
            print(json.dumps({"job": job, "out": None, "files": []}, indent=2))
        raise _job_failure(job)

    with tempfile.TemporaryFile() as tmp:
        with ctx.client.stream("GET", f"/api/jobs/{job_id}/result") as response:
            for chunk in response.iter_bytes():
                tmp.write(chunk)
        tmp.seek(0)
        out_dir.mkdir(parents=True, exist_ok=True)
        target, written = extract(tmp, out_dir, name, job_id)
    try:  # the result is downloaded; the hub's copy is no longer needed
        ctx.client.request("DELETE", f"/api/jobs/{job_id}")
    except CliError:
        pass

    if ns.json:
        print(
            json.dumps(
                {"job": job, "out": _absolute(target), "files": [_absolute(p) for p in written]},
                indent=2,
            )
        )
        return EXIT_OK
    elapsed = time.monotonic() - started
    ctx.err.print(f"[green]done:[/] {escape(name)} ({elapsed:.1f} s) → {escape(_shown(target))}")
    for path in written:
        ctx.out.print(Text(f"  {_shown(path)}"))
    return EXIT_OK


def cmd_start(
    ctx: Ctx, name: str, keep: str | None, evict: bool, wait: bool, open_ui: bool, browser: bool
) -> int:
    entry = _entry(ctx, name)
    if open_ui and entry["kind"] != "app":
        raise CliError(f"{name} is a model; it has no UI", f"mshub run {name} --help")
    # On first start, show the build with its progress. If weights are missing, the hub rejects
    # the request without building.
    if entry["state"] == "absent" and all(w["present"] for w in entry.get("weights", [])):
        _build(ctx, name, clean=False)
    body = {"keep": keep, "evict": evict, "wait": wait}
    with ctx.err.status(Text(f"starting {name}…")):
        result = ctx.client.post(f"/api/entries/{name}/start", json=body, long=True)
    url = result.get("url")
    ctx.out.print(Text(f"{name}: {result['state']}" + (f" → {url}" if url else "")))
    if open_ui and browser and url:
        ctx.browser(url)
    return EXIT_OK


def cmd_stop(ctx: Ctx, name: str) -> int:
    result = ctx.client.post(f"/api/entries/{name}/stop")
    ctx.out.print(Text(f"{name}: {result['state']}"))
    return EXIT_OK


def cmd_ps(ctx: Ctx) -> int:
    data = ctx.client.get("/api/ps")
    if data["entries"]:
        ctx.out.print(ps_table(data))
    else:
        ctx.out.print("no running entries")
    ctx.out.print(vram_line(data))
    return EXIT_OK


def cmd_logs(ctx: Ctx, name: str, follow: bool, tail: int) -> int:
    path = f"/api/entries/{name}/logs"
    if not follow:
        sys.stdout.write(ctx.client.request("GET", path, params={"tail": tail}).text)
        return EXIT_OK
    try:
        with ctx.client.stream("GET", path, params={"tail": tail, "follow": "true"}) as response:
            for chunk in response.iter_text():
                sys.stdout.write(chunk)
                sys.stdout.flush()
    except KeyboardInterrupt:
        pass
    return EXIT_OK


def cmd_build(ctx: Ctx, name: str, clean: bool) -> int:
    _entry(ctx, name)
    _build(ctx, name, clean)
    return EXIT_OK


def cmd_docs(ctx: Ctx, out: Path | None) -> int:
    entries = sorted(ctx.client.get("/api/catalog"), key=lambda e: e["name"])
    full = [
        e if e.get("state") == "invalid" else ctx.client.get(f"/api/catalog/{e['name']}")
        for e in entries
    ]
    text = docs_md(full, datetime.now())
    if out is None:
        sys.stdout.write(text)
    else:
        out.write_text(text, encoding="utf-8", newline="\n")
        ctx.err.print(f"written: {escape(_shown(out))}")
    return EXIT_OK


# ── entry point ──────────────────────────────────────────────────────────────


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mshub",
        description="mshub — model and service hub. Hub address: MSHUB_URL.",
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=f"mshub {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND", title="commands")

    p = sub.add_parser("ls", help="catalog table", allow_abbrev=False)
    p.add_argument("--tag", help="only entries with this tag")
    p = sub.add_parser("info", help="full help and weight status of an entry", allow_abbrev=False)
    p.add_argument("name", metavar="NAME")
    sub.add_parser("run", help="run a job on a model (mshub run <name> --help)", add_help=False)
    for command, text in (
        ("open", "start an app and open its UI"),
        ("start", "start an entry"),
    ):
        p = sub.add_parser(command, help=text, allow_abbrev=False)
        p.add_argument("name", metavar="NAME")
        p.add_argument("--keep", metavar="DURATION", help="idle timeout, e.g. 30m, 2h, never")
        p.add_argument("--evict", action="store_true", help="if VRAM is short, also stop idle apps")
        p.add_argument(
            "--wait", action="store_true", help="if VRAM is short, wait until there is room"
        )
        if command == "open":
            p.add_argument(
                "--no-browser",
                action="store_true",
                help="do not open the browser, print the address",
            )
    p = sub.add_parser("stop", help="stop an entry", allow_abbrev=False)
    p.add_argument("name", metavar="NAME")
    sub.add_parser("ps", help="running entries, idle time left, VRAM", allow_abbrev=False)
    p = sub.add_parser("logs", help="container logs of an entry", allow_abbrev=False)
    p.add_argument("name", metavar="NAME")
    p.add_argument("-f", "--follow", action="store_true", help="follow new lines")
    p.add_argument("--tail", type=int, default=200, metavar="N", help="last N lines (default: 200)")
    p = sub.add_parser("build", help="build the image of an entry", allow_abbrev=False)
    p.add_argument("name", metavar="NAME")
    p.add_argument("--clean", action="store_true", help="stop it and delete its volumes first")
    p = sub.add_parser(
        "docs", help="the whole catalog as one markdown document", allow_abbrev=False
    )
    p.add_argument("--out", type=Path, metavar="FILE", help="write to a file (default: stdout)")
    return parser


def _dispatch(ctx: Ctx, argv: list[str], args: argparse.Namespace | None) -> int:
    if not argv:
        return cmd_ls(ctx, None, hint=True)
    if args is None:
        return cmd_run(ctx, argv[1:])
    match args.command:
        case "ls":
            return cmd_ls(ctx, args.tag)
        case "info":
            return cmd_info(ctx, args.name)
        case "open" | "start":
            browser = args.command == "open" and not args.no_browser
            return cmd_start(
                ctx, args.name, args.keep, args.evict, args.wait, args.command == "open", browser
            )
        case "stop":
            return cmd_stop(ctx, args.name)
        case "ps":
            return cmd_ps(ctx)
        case "logs":
            return cmd_logs(ctx, args.name, args.follow, args.tail)
        case "build":
            return cmd_build(ctx, args.name, args.clean)
        case "docs":
            return cmd_docs(ctx, args.out)
    raise AssertionError(args.command)


def main(
    argv: list[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    transport: httpx2.BaseTransport | None = None,
    browser: Callable[[str], Any] = webbrowser.open,
    poll_s: float = 0.25,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """`transport`, `browser` and `sleep` are for tests."""
    argv = sys.argv[1:] if argv is None else argv
    env = os.environ if env is None else env
    # Redirected output (file, pipe, NUL) can be cp1252: non-ASCII characters must not raise.
    # On Windows NUL returns True from isatty(), so the test is the encoding (a real console is
    # already UTF-8).
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        if encoding != "utf8" and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    err = Console(stderr=True, highlight=False, soft_wrap=True)
    parser = _parser()
    try:
        # The flags of `run` come from the entry's manifest; cmd_run parses them.
        # Bare `mshub` is the status table (decisions/0011); help is `mshub --help`.
        args = None if not argv or argv[0] == "run" else parser.parse_args(argv)
        base_url = env.get("MSHUB_URL", "").strip()
        if not base_url:
            raise CliError(
                "MSHUB_URL is not set",
                "in PowerShell: setx MSHUB_URL http://127.0.0.1:7700 — then open a new window",
            )
        client = HubClient(base_url, transport)
        ctx = Ctx(client, Console(highlight=False), err, browser, poll_s, sleep)
        try:
            return _dispatch(ctx, argv, args)
        finally:
            client.close()
    except SystemExit as exc:  # argparse: --help (0) and usage errors (2)
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE
    except CliError as exc:
        err.print(f"[red]error:[/] {escape(exc.message)}")
        if exc.hint:
            err.print(f"[dim]→ {escape(exc.hint)}[/]")
        return exc.exit_code
    except KeyboardInterrupt:
        return EXIT_INTERRUPTED
