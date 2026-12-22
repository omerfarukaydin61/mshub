from __future__ import annotations

import io
import json
import sys

import httpx2
import pytest
from conftest import err, make_zip

from mshub_cli.cli import main
from mshub_cli.errors import CliError
from mshub_cli.output import extract
from mshub_cli.render import duration

# ── environment and reaching the hub ─────────────────────────────────────────


def test_no_url(cli):
    code, _, stderr = cli("ls", env={})
    assert code == 2
    assert "MSHUB_URL" in stderr and "setx" in stderr


def test_help_needs_no_hub(cli):
    code, out, _ = cli("ls", "--help", env={})
    assert code == 0 and "--tag" in out
    code, out, _ = cli("--help", env={})
    assert code == 0 and "commands" in out


def test_hub_unreachable(capsys):
    def refuse(request):
        raise httpx2.ConnectError("connection refused", request=request)

    code = main(
        ["ls"], env={"MSHUB_URL": "http://127.0.0.1:7700"}, transport=httpx2.MockTransport(refuse)
    )
    stderr = capsys.readouterr().err
    assert code == 3
    assert "cannot reach the hub" in stderr and "make up" in stderr


def test_unknown_flag_is_a_usage_error(cli):
    code, _, stderr = cli("ls", "--bogus")
    assert code == 2 and "unrecognized arguments" in stderr


# ── catalog ──────────────────────────────────────────────────────────────────


def test_ls(cli):
    code, out, _ = cli("ls")
    assert code == 0
    for name in ("echo", "typed", "sam", "gui", "broken"):
        assert name in out
    assert "[type=literal]" in out  # the error text was not taken for markup
    rows = {line.split()[0]: line for line in out.splitlines() if line.strip()}
    assert "● ready running a job" in rows["typed"]
    assert "● startable" in rows["echo"]
    assert "● startable built on first run" in rows["gui"]
    assert "● blocked weights missing → mshub info sam" in rows["sam"]
    assert "● blocked invalid manifest" in rows["broken"]
    assert "● ready  ● startable  ● blocked" in out and "VRAM: 0 / 15 GB" in out
    assert "mshub --help" not in out
    code, out, _ = cli("ls", "--tag", "demo")
    assert "typed" in out and "echo" not in out
    code, _, stderr = cli("ls", "--tag", "nope")
    assert code == 0 and "no matching entries" in stderr


def test_bare_mshub_is_the_status_board(cli):
    code, out, _ = cli()
    assert code == 0
    assert "● blocked" in out and "VRAM: 0 / 15 GB" in out
    assert "commands: mshub --help" in out


def test_bare_mshub_needs_the_hub(cli):
    code, _, stderr = cli(env={})
    assert code == 2 and "MSHUB_URL" in stderr


def test_info(cli):
    code, out, _ = cli("info", "sam")
    assert code == 0
    assert "Segmentation" in out and "hf download facebook/sam3" in out
    code, out, _ = cli("info", "gui")
    assert "mshub open gui" in out and "18188" in out


def test_info_unknown_and_invalid(cli):
    code, _, stderr = cli("info", "nope")
    assert code == 2 and "not in the catalog" in stderr and "mshub ls" in stderr
    code, _, stderr = cli("info", "broken")
    assert code == 2 and "invalid manifest" in stderr


def test_docs(cli, tmp_path):
    code, _, stderr = cli("docs", "--out", "catalog.md")
    assert code == 0 and "catalog.md" in stderr
    text = (tmp_path / "catalog.md").read_text(encoding="utf-8")
    for name in ("echo", "typed", "sam", "gui", "broken"):
        assert f'<a id="{name}"></a>' in text
    assert "`--msg TEXT`" in text and "hf download facebook/sam3" in text
    code, out, _ = cli("docs")
    assert out.startswith("# mshub catalog")


# ── run ──────────────────────────────────────────────────────────────────────


def test_run_help(cli, hub):
    code, out, _ = cli("run", "echo", "--help")
    assert code == 0
    assert "--msg" in out and "--fail / --no-fail" in out and "--keep" in out
    assert "mshub run echo --msg hello" in out
    assert hub.submitted == []
    code, out, _ = cli("run", "--help")
    assert code == 0 and "mshub run <name> --help" in out


def test_run_writes_result_and_cleans_up(cli, hub, tmp_path):
    (tmp_path / "one.jpg").write_bytes(b"JPEG")
    code, out, stderr = cli("run", "echo", "--msg", "hi", "--file", "one.jpg", "--keep", "30m")
    assert code == 0, stderr
    sent = hub.submitted[0]
    assert sent["fields"]["entry"] == "echo" and sent["fields"]["keep"] == "30m"
    assert json.loads(sent["fields"]["params"]) == {"msg": "hi"}  # the hub fills in the defaults
    assert sent["files"] == {"file": ("one.jpg", b"JPEG")}
    assert (tmp_path / "result.json").is_file()
    assert (tmp_path / "files" / "a.txt").read_bytes() == b"A"
    assert "done" in stderr and "result.json" in out
    assert hub.deleted == [next(iter(hub.jobs))]  # result downloaded, the hub's copy deleted


def test_run_never_overwrites(cli, hub, tmp_path):
    cli("run", "echo")
    (tmp_path / "files" / "a.txt").write_bytes(b"the user's")
    code, _, _ = cli("run", "echo")
    assert code == 0
    second = list(hub.jobs)[1]
    sub = tmp_path / f"echo-{second[-8:].lower()}"
    assert (sub / "result.json").is_file()
    assert (tmp_path / "files" / "a.txt").read_bytes() == b"the user's"


def test_run_out_dir(cli, tmp_path):
    code, _, _ = cli("run", "echo", "--out", "results/one")
    assert code == 0 and (tmp_path / "results" / "one" / "result.json").is_file()


def test_run_param_types(cli, hub, tmp_path):
    (tmp_path / "x.png").write_bytes(b"PNG")
    (tmp_path / "cfg.json").write_text('{"a": [1, 2]}', encoding="utf-8")
    code, _, stderr = cli(
        "run",
        "typed",
        "--image",
        "x.png",
        "--count",
        "3",
        "--ratio",
        "0.5",
        "--mode",
        "best",
        "--box",
        "10,20.5",
        "30",
        "40",
        "--cfg",
        "@cfg.json",
        "--no-flip",
        "--evict",
        "--wait",
    )
    assert code == 0, stderr
    fields = hub.submitted[0]["fields"]
    assert json.loads(fields["params"]) == {
        "count": 3,
        "ratio": 0.5,
        "mode": "best",
        "box": [10, 20.5, 30, 40],
        "cfg": {"a": [1, 2]},
        "flip": False,
    }
    assert fields["evict"] == "true" and fields["wait"] == "true"


def test_run_usage_errors(cli, hub, tmp_path):
    code, _, stderr = cli("run", "typed")
    assert code == 2 and "--image is required" in stderr
    code, _, stderr = cli("run", "typed", "--image", "missing.png")
    assert code == 2 and "file not found" in stderr
    (tmp_path / "x.png").write_bytes(b"PNG")
    code, _, stderr = cli("run", "typed", "--image", "x.png", "--count", "three")
    assert code == 2 and "expected an integer" in stderr
    code, _, stderr = cli("run", "typed", "--image", "x.png", "--mode", "slow")
    assert code == 2 and "invalid choice" in stderr
    code, _, stderr = cli("run", "typed", "--image", "x.png", "--cfg", "{broken")
    assert code == 2 and "not valid JSON" in stderr
    code, _, stderr = cli("run", "echo", "--ms", "abbreviated")  # abbreviated flags are rejected
    assert code == 2 and "unrecognized" in stderr
    code, _, stderr = cli("run", "gui")
    assert code == 2 and "mshub open gui" in stderr
    assert hub.submitted == []


def test_run_json(cli, tmp_path):
    code, out, _ = cli("run", "echo", "--out", "results", "--json")
    assert code == 0
    data = json.loads(out)
    assert data["job"]["state"] == "done"
    root = (tmp_path / "results").resolve().as_posix()
    assert data["out"] == root  # readable by an agent from any directory: absolute, `/`-separated
    assert sorted(data["files"]) == [f"{root}/files/a.txt", f"{root}/result.json"]


def test_run_progress_lines_without_terminal(cli, hub):
    hub.script = ["queued", "building", "building", "starting", "running", "running", "done"]
    code, _, stderr = cli("run", "echo")
    assert code == 0
    progress = [line for line in stderr.splitlines() if line.startswith("echo: ")]
    assert [line.split()[1] for line in progress] == ["queued", "building", "starting", "running"]


def test_run_job_errors_map_to_exit_codes(cli, hub):
    cases = [
        ({"code": "weights_missing", "error": "weights missing", "hint": "hf download x/y"}, 4),
        ({"code": "vram_busy", "error": "not enough VRAM", "hint": "--evict"}, 4),
        ({"code": "infer_failed", "error": "the model blew up", "hint": ""}, 5),
        ({"code": "bad_input", "error": "corrupt image", "hint": ""}, 2),
        ({"code": "crashed", "error": "exited", "hint": "mshub logs echo"}, 5),
    ]
    for error, expected in cases:
        hub.script, hub.job_error = ["queued", "starting", "error"], error
        code, _, stderr = cli("run", "echo")
        assert code == expected, error
        assert error["error"] in stderr and error["hint"] in stderr


def test_run_job_error_json(cli, hub):
    hub.script = ["error"]
    hub.job_error = {"code": "infer_failed", "error": "blew up", "hint": ""}
    code, out, _ = cli("run", "echo", "--json")
    assert code == 5 and json.loads(out)["job"]["error"]["code"] == "infer_failed"


def test_run_submit_rejected(cli, hub):
    hub.submit_error = err("bad_params", "msg: 3 is invalid (string)", "mshub run echo --help", 400)
    code, _, stderr = cli("run", "echo", "--msg", "x")
    assert code == 2 and "is invalid" in stderr


def test_run_ctrl_c_cancels_queued_job(hub, capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    hub.script = ["queued"] * 10

    def interrupt(_):
        raise KeyboardInterrupt

    code = main(
        ["run", "echo"],
        env={"MSHUB_URL": "http://hub.test"},
        transport=httpx2.MockTransport(hub.handler),
        poll_s=0,
        sleep=interrupt,
    )
    assert code == 130
    assert hub.deleted == list(hub.jobs)
    assert "job cancelled" in capsys.readouterr().err


def test_run_ctrl_c_running_job(hub, capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    hub.script = ["running"] * 10

    def interrupt(_):
        raise KeyboardInterrupt

    code = main(
        ["run", "echo"],
        env={"MSHUB_URL": "http://hub.test"},
        transport=httpx2.MockTransport(hub.handler),
        poll_s=0,
        sleep=interrupt,
    )
    assert code == 130 and hub.deleted == []
    assert "still running" in capsys.readouterr().err


# ── lifecycle ────────────────────────────────────────────────────────────────


def test_open_builds_then_starts_and_opens_browser(cli, hub):
    hub.script = ["building", "done"]
    code, out, stderr = cli("open", "gui", "--keep", "1h", "--evict")
    assert code == 0, stderr
    assert ("POST", "/api/entries/gui/build") in hub.requests
    assert hub.started == [{"keep": "1h", "evict": True, "wait": False}]
    assert "http://127.0.0.1:18188/" in out
    assert cli.opened == ["http://127.0.0.1:18188/"]


def test_open_no_browser_and_model(cli, hub):
    hub.entries["gui"]["state"] = "built"
    code, _, _ = cli("open", "gui", "--no-browser")
    assert code == 0 and cli.opened == []
    assert ("POST", "/api/entries/gui/build") not in hub.requests
    code, _, stderr = cli("open", "echo")
    assert code == 2 and "mshub run echo" in stderr


def test_start_skips_build_when_weights_missing(cli, hub):
    hub.start_error = err("weights_missing", "weights missing", "hf download facebook/sam3")
    code, _, stderr = cli("start", "sam")
    assert code == 4 and "hf download facebook/sam3" in stderr
    assert ("POST", "/api/entries/sam/build") not in hub.requests


def test_stop(cli):
    code, out, _ = cli("stop", "echo")
    assert code == 0 and "built" in out


def test_build(cli, hub):
    hub.script = ["queued", "building", "done"]
    code, _, stderr = cli("build", "echo", "--clean")
    assert code == 0 and "built" in stderr
    hub.script, hub.job_error = (
        ["building", "error"],
        {
            "code": "build_failed",
            "error": "#7 ERROR: pip",
            "hint": "",
        },
    )
    code, _, stderr = cli("build", "echo")
    assert code == 5 and "#7 ERROR: pip" in stderr


def test_ps(cli, hub):
    code, out, _ = cli("ps")
    assert code == 0 and "no running entries" in out and "VRAM: 0 / 15 GB" in out
    hub.ps = {
        "entries": [
            {
                "name": "echo",
                "kind": "model",
                "state": "ready",
                "since": None,
                "last_used": None,
                "idle_timeout": 120,
                "idle_left": 95,
                "vram_gb": 0,
                "url": None,
                "error": None,
            },
            {
                "name": "gui",
                "kind": "app",
                "state": "ready",
                "since": None,
                "last_used": None,
                "idle_timeout": None,
                "idle_left": None,
                "vram_gb": 8,
                "url": "http://127.0.0.1:18188/",
                "error": None,
            },
        ],
        "vram_used_gb": 8,
        "vram_budget_gb": 15,
    }
    code, out, _ = cli("ps")
    assert "1m 35s" in out and "never" in out and "VRAM: 8 / 15 GB" in out


def test_logs(cli):
    code, out, _ = cli("logs", "echo", "--tail", "5")
    assert code == 0 and out == "last 5 lines\n"
    code, out, _ = cli("logs", "echo", "-f")
    assert code == 0 and out == "one\ntwo\n"


# ── units ────────────────────────────────────────────────────────────────────


def test_duration():
    assert [duration(s) for s in (None, 0, 45, 60, 95, 3600, 5400)] == [
        "never",
        "0s",
        "45s",
        "1m",
        "1m 35s",
        "1h",
        "1h 30m",
    ]


def test_extract_rejects_unsafe_paths(tmp_path):
    for bad in ("../escape.txt", "/absolute.txt", "a/../../escape.txt", "C:/x.txt", "a\\..\\..\\x"):
        with pytest.raises(CliError, match="unsafe path"):
            extract(io.BytesIO(make_zip({bad: b"x"})), tmp_path, "echo", "01JTESTABCDEFGH")
    assert list(tmp_path.iterdir()) == []


def test_extract_bad_zip(tmp_path):
    with pytest.raises(CliError, match="not a valid zip"):
        extract(io.BytesIO(b"not a zip"), tmp_path, "echo", "01J")


def test_help_keeps_angle_brackets(cli, hub):
    hub.entries["echo"]["params"][1]["help"] = "File to return (files/<name>)"
    code, out, _ = cli("run", "echo", "--help")
    assert code == 0 and "files/<name>" in out
    code, out, _ = cli("info", "echo")
    assert "files/<name>" in out and "echo — test entry" in out


class _NulLikeStream(io.TextIOWrapper):
    """NUL on Windows: isatty() is True but the encoding is cp1252."""

    def isatty(self) -> bool:
        return True


def test_help_to_non_utf8_tty_does_not_crash(monkeypatch):
    out = _NulLikeStream(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", _NulLikeStream(io.BytesIO(), encoding="cp1252"))
    assert main(["--help"], env={}) == 0
    out.flush()
    assert "mshub — model and service hub" in out.buffer.getvalue().decode("utf-8")


def test_polling_starts_fast_and_backs_off(hub, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    hub.script = ["queued"] * 20 + ["running", "done"]
    delays: list[float] = []
    code = main(
        ["run", "echo", "--msg", "x"],
        env={"MSHUB_URL": "http://hub.test"},
        transport=httpx2.MockTransport(hub.handler),
        poll_s=0.25,
        sleep=delays.append,
    )
    assert code == 0, capsys.readouterr().err
    assert delays[0] == pytest.approx(0.02)
    assert delays == sorted(delays)
    assert max(delays) == pytest.approx(0.25)
