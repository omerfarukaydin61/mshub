# mshub-cli

English · [Türkçe](README.tr.md)

The `mshub` command: a thin HTTP client for the hub.
- Builds flags from the entry's manifest and uploads the input files.
- Follows the job and extracts the result into the current folder without overwriting anything.
- Opens app UIs in the browser.

It is a host tool; it has no Dockerfile and no compose service
([../mshub-docs/decisions/0007-python-everywhere.md](../mshub-docs/decisions/0007-python-everywhere.md)).

Language / framework: Python ≥ 3.12, `httpx2`, `rich` (`uv`). Arguments use the stdlib `argparse`.

## Installing and running

```powershell
uv tool install --editable ./mshub-cli     # from the umbrella root; puts mshub on PATH
setx MSHUB_URL http://127.0.0.1:7700       # once; then open a new terminal

mshub                                      # status table: every entry green / orange / red
mshub info echo
mshub run echo --msg hello --file .\one.jpg
mshub ps
```

Tests (in this directory): `uv run pytest`. The tests run against a fake hub
(httpx2 `MockTransport`); no real hub is needed.

## Agent skill

`skill/SKILL.md` tells other Claude sessions how to use mshub: status with `mshub`, parameters
with `info`, a job with `run --json`, the outcome from the exit code. It does not repeat flags
or models; it teaches agents to get them from the CLI. To install: `make install-skill` in the
umbrella root.

## Environment variables

| Variable | Example | Description |
|---|---|---|
| `MSHUB_URL` | `http://127.0.0.1:7700` | hub base address (Windows user env); no default |

## Commands

Commands, flag rules and exit codes are in
[03-contracts.md §5](../mshub-docs/03-contracts.md#5-cli-surface-user--cli).

## Modules (`src/mshub_cli/`)

| Module | Role |
|---|---|
| `cli.py` | commands, job polling (cancel with Ctrl+C), `main` |
| `client.py` | hub API client; error object → `CliError`, unreachable hub → exit 3 |
| `params.py` | `run` flags from manifest parameters, and type conversion |
| `output.py` | extracting the result zip safely and without overwriting |
| `render.py` | tables; markdown help from a single source for `info`, `run --help` and `docs` |
| `errors.py` | exit codes and the hub error code mapping (03 §4) |
