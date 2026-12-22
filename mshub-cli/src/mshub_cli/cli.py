"""`mshub` komutu — mshub-docs/03-sozlesmeler.md §5.

Hub adresi `MSHUB_URL`'den gelir (varsayılanı yok). İlerleme ve hatalar stderr'e, sonuçlar
stdout'a yazılır; böylece `--json` çıktısı temiz kalır.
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

# argparse'ın kendi metinleri (gettext). Bulunmayan metin İngilizce kalır.
_TR = {
    "usage: ": "kullanım: ",
    "positional arguments": "konumsal argümanlar",
    "options": "seçenekler",
    "show this help message and exit": "bu yardımı göster",
    "show program's version number and exit": "sürümü göster",
    "the following arguments are required: %s": "şu argümanlar zorunlu: %s",
    "unrecognized arguments: %s": "tanınmayan argümanlar: %s",
    "invalid choice: %(value)r (choose from %(choices)s)": "geçersiz seçim: %(value)r (şunlardan biri: %(choices)s)",
    "invalid %(type)s value: %(value)r": "geçersiz %(type)s değeri: %(value)r",
    "expected one argument": "bir değer bekleniyor",
    "expected at least one argument": "en az bir değer bekleniyor",
    "argument %(argument_name)s: %(message)s": "%(argument_name)s: %(message)s",
    "%(prog)s: error: %(message)s\n": "%(prog)s: hata: %(message)s\n",
    "ambiguous option: %(option)s could match %(matches)s": "belirsiz seçenek: %(option)s → %(matches)s",
}
_gettext = argparse._  # type: ignore[attr-defined]
argparse._ = lambda text: _TR.get(text, _gettext(text))  # type: ignore[attr-defined]


@dataclass
class Ctx:
    client: HubClient
    out: Console
    err: Console
    browser: Callable[[str], Any]
    poll_s: float
    sleep: Callable[[float], None]


# ── yardımcılar ──────────────────────────────────────────────────────────────


def _shown(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve())) or "."
    except ValueError:
        return str(path)


def _absolute(path: Path) -> str:
    """`--json` yolları: mutlak, `/` ayraçlı (PowerShell de Git Bash de açar)."""
    return path.resolve().as_posix()


def _entry(ctx: Ctx, name: str) -> dict[str, Any]:
    entry = ctx.client.get(f"/api/catalog/{name}")
    if entry.get("state") == "invalid":
        raise CliError(
            f"{name}: geçersiz manifest: {entry.get('error', '')}", f"services/{name}/mshub.yaml"
        )
    return entry


def _job_failure(job: dict[str, Any]) -> CliError:
    if job["state"] == "cancelled":
        return CliError("iş iptal edildi", "", EXIT_FAILED)
    return from_error_object(job.get("error"), EXIT_FAILED)


def wait_job(ctx: Ctx, job_id: str, label: str) -> dict[str, Any]:
    """İş bitene kadar yoklar; Ctrl+C kuyruktaki işi iptal eder.

    Aralık 20 ms'den başlar, her yoklamada 1,2 katına çıkar, `poll_s`'de durur: sıcak bir
    model işi ~0,2 sn sürer, sabit 250 ms'lik aralık bitişten sonra boş bekletirdi.
    """
    started = time.monotonic()
    delay = min(FIRST_POLL_S, ctx.poll_s)
    # Terminal yoksa (boru, agent) gösterge çizilmez: durum değişince bir satır basılır.
    # Derleme satırları basılmaz; yalnız derlemeye geçiş.
    lines = not ctx.err.is_terminal
    last: tuple[str, str] | None = None
    try:
        with ctx.err.status(Text(f"{label}: gönderildi")) as status:
            while True:
                job = ctx.client.get(f"/api/jobs/{job_id}")
                if job["state"] in TERMINAL:
                    return job
                message = f" — {job['message']}" if job.get("message") else ""
                elapsed = time.monotonic() - started
                text = f"{label}: {job['state']}{message} ({elapsed:.0f} sn)"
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
                    f"iş hub'da sürüyor ({job_id}); çalışan iş durdurulamaz",
                    "sonucunu hub saklama süresi dolunca siler",
                    EXIT_INTERRUPTED,
                ) from None
            raise
        raise CliError(f"iş iptal edildi ({job_id})", "", EXIT_INTERRUPTED) from None


def _build(ctx: Ctx, name: str, clean: bool) -> None:
    params = {"clean": "true"} if clean else None
    job_id = ctx.client.post(f"/api/entries/{name}/build", params=params)["job_id"]
    job = wait_job(ctx, job_id, f"{name} derleniyor")
    if job["state"] != "done":
        raise _job_failure(job)
    ctx.err.print(f"[green]derlendi:[/] {escape(name)}")


# ── komutlar ─────────────────────────────────────────────────────────────────


def cmd_ls(ctx: Ctx, tag: str | None, hint: bool = False) -> int:
    """`hint`: çıplak `mshub` — tablonun altına komut ipucu."""
    entries = sorted(ctx.client.get("/api/catalog"), key=lambda e: e["name"])
    if tag:
        entries = [e for e in entries if tag in e.get("tags", [])]
    if not entries:
        ctx.err.print("eşleşen öğe yok" if tag else "katalog boş")
        return EXIT_OK
    ctx.out.print(catalog_table(entries))
    ctx.out.print()
    ctx.out.print(f"{LEGEND}   [dim]{vram_line(ctx.client.get('/api/ps'))}[/]")
    if hint:
        ctx.out.print(
            "[dim]komutlar: mshub --help · bir öğenin yardımı: mshub info <ad> · "
            "bütün katalog: mshub docs[/]"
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
            "mshub run <ad> [--<parametre> DEĞER …] [--out DİZİN] [--keep SÜRE] [--evict] [--wait] [--json]",
            "```",
            "",
            "Öğenin parametreleri: `mshub run <ad> --help`. Öğeler: `mshub ls`.",
            "",
            "## Ortak bayraklar",
            "",
            *common_flags_md(),
        ]
        ctx.out.print(Markdown("\n".join(text)))
        return EXIT_OK if argv else EXIT_USAGE
    name, rest = argv[0], argv[1:]
    if name.startswith("-"):
        raise CliError(f"öğe adı bekleniyor, gelen {name!r}", "mshub run <ad> --help")
    entry = _entry(ctx, name)
    if entry["kind"] == "app":
        raise CliError(f"{name} bir uygulama; iş almaz", f"mshub open {name}")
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
    try:  # sonuç indirildi; hub'daki kopyaya gerek yok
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
    ctx.err.print(f"[green]tamam:[/] {escape(name)} ({elapsed:.1f} sn) → {escape(_shown(target))}")
    for path in written:
        ctx.out.print(Text(f"  {_shown(path)}"))
    return EXIT_OK


def cmd_start(
    ctx: Ctx, name: str, keep: str | None, evict: bool, wait: bool, open_ui: bool, browser: bool
) -> int:
    entry = _entry(ctx, name)
    if open_ui and entry["kind"] != "app":
        raise CliError(f"{name} bir model; arayüzü yok", f"mshub run {name} --help")
    # İlk açılışta derlemeyi ilerlemesiyle göster. Ağırlık eksikse hub derlemeden reddeder.
    if entry["state"] == "absent" and all(w["present"] for w in entry.get("weights", [])):
        _build(ctx, name, clean=False)
    body = {"keep": keep, "evict": evict, "wait": wait}
    with ctx.err.status(Text(f"{name} başlatılıyor…")):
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
        ctx.out.print("çalışan öğe yok")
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
        ctx.err.print(f"yazıldı: {escape(_shown(out))}")
    return EXIT_OK


# ── giriş ────────────────────────────────────────────────────────────────────


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mshub",
        description="mshub — model ve servis merkezi. Hub adresi: MSHUB_URL.",
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=f"mshub {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="KOMUT", title="komutlar")

    p = sub.add_parser("ls", help="katalog tablosu", allow_abbrev=False)
    p.add_argument("--tag", help="yalnız bu etiketi taşıyanlar")
    p = sub.add_parser("info", help="öğenin tam yardımı ve ağırlık durumu", allow_abbrev=False)
    p.add_argument("name", metavar="AD")
    sub.add_parser("run", help="modelde iş çalıştır (mshub run <ad> --help)", add_help=False)
    for command, text in (
        ("open", "uygulamayı başlat ve arayüzünü aç"),
        ("start", "öğeyi ayağa kaldır"),
    ):
        p = sub.add_parser(command, help=text, allow_abbrev=False)
        p.add_argument("name", metavar="AD")
        p.add_argument("--keep", metavar="SÜRE", help="boşta süresi, ör. 30m, 2h, never")
        p.add_argument(
            "--evict", action="store_true", help="VRAM yetmezse boştaki uygulamaları da durdur"
        )
        p.add_argument("--wait", action="store_true", help="VRAM yetmezse yer açılana kadar bekle")
        if command == "open":
            p.add_argument("--no-browser", action="store_true", help="tarayıcı açma, adresi yaz")
    p = sub.add_parser("stop", help="öğeyi durdur", allow_abbrev=False)
    p.add_argument("name", metavar="AD")
    sub.add_parser("ps", help="çalışan öğeler, kalan boşta süresi, VRAM", allow_abbrev=False)
    p = sub.add_parser("logs", help="öğenin konteyner logları", allow_abbrev=False)
    p.add_argument("name", metavar="AD")
    p.add_argument("-f", "--follow", action="store_true", help="yeni satırları izle")
    p.add_argument("--tail", type=int, default=200, metavar="N", help="son N satır (vars. 200)")
    p = sub.add_parser("build", help="öğenin imajını derle", allow_abbrev=False)
    p.add_argument("name", metavar="AD")
    p.add_argument("--clean", action="store_true", help="önce durdur ve volume'larını sil")
    p = sub.add_parser("docs", help="bütün katalog tek markdown belgesi", allow_abbrev=False)
    p.add_argument("--out", type=Path, metavar="DOSYA", help="dosyaya yaz (vars. stdout)")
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
    """`transport`, `browser`, `sleep` testler içindir."""
    argv = sys.argv[1:] if argv is None else argv
    env = os.environ if env is None else env
    # Yönlendirilmiş çıktı (dosya, boru, NUL) cp1252 olabilir: Türkçe karakterler hata vermesin.
    # NUL Windows'ta isatty() True döner; ölçüt bu yüzden kodlamadır (gerçek konsol zaten UTF-8).
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        if encoding != "utf8" and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    err = Console(stderr=True, highlight=False, soft_wrap=True)
    parser = _parser()
    try:
        # `run`'ın bayrakları öğenin manifestinden gelir; onu cmd_run ayrıştırır.
        # Çıplak `mshub` durum tablosudur (kararlar/0011); yardım `mshub --help`.
        args = None if not argv or argv[0] == "run" else parser.parse_args(argv)
        base_url = env.get("MSHUB_URL", "").strip()
        if not base_url:
            raise CliError(
                "MSHUB_URL tanımlı değil",
                "PowerShell'de: setx MSHUB_URL http://127.0.0.1:7700 — sonra yeni pencere açın",
            )
        client = HubClient(base_url, transport)
        ctx = Ctx(client, Console(highlight=False), err, browser, poll_s, sleep)
        try:
            return _dispatch(ctx, argv, args)
        finally:
            client.close()
    except SystemExit as exc:  # argparse: --help (0) ve kullanım hatası (2)
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE
    except CliError as exc:
        err.print(f"[red]hata:[/] {escape(exc.message)}")
        if exc.hint:
            err.print(f"[dim]→ {escape(exc.hint)}[/]")
        return exc.exit_code
    except KeyboardInterrupt:
        return EXIT_INTERRUPTED
