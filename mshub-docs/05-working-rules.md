# Working rules

## Git

- **Identity:** whatever `git config user.name` / `user.email` resolves to in this repo (today:
  the global `~/.gitconfig`). It is never overridden with `--author`, `-c user.*` or
  `GIT_AUTHOR_*` / `GIT_COMMITTER_*`. No AI attribution line or trailer is added.
- **Permission:** no commit, tag, remote creation or push unless the user explicitly asks for it.
- **Message format:** the subject line is only the version; the body is a 67-column banner. Change
  descriptions are in Turkish. Versions start at `v0.0.1`; unless the user says otherwise, every
  commit goes up by one patch step:

  ```
  v0.0.1
  *******************************************************************
  *  Tarih: yyyy-mm-dd                                              *
  *  Yazanlar: <git user.name>                                      *
  *  Gelistirmeler:                                                 *
  *   - <change>                                                    *
  *                                                                 *
  *  Versiyon: v0.0.1                                               *
  *******************************************************************
  ```
- **Single repo:** `mshub-platform/` is a single git repo; `git init` is never run in component
  directories. Trial projects that are not part of the platform are created outside the umbrella.
- **Commit scope:** components that change together (the two sides of a contract) and the docs
  that describe the change go into one commit.
- **Release:** `<component>/vX.Y.Z` tags, only when the user asks.
- **Remote repo:** GitHub, public. Personal information, absolute host paths and secrets are not
  committed.

## Compatibility policy

There is no backward compatibility. When a behavior, endpoint, manifest field, env variable or
path changes, the old one is removed in the same commit. No aliases, fallbacks, deprecated paths
or "let's keep both for now". Docs are rewritten to describe only the new state. The only
exception is a constraint imposed by an external system; these are never assumed, the user is
asked.

## Language

Everything in the repo is in English; the READMEs and docs also exist in Turkish (`README.tr.md`,
`mshub-docs/tr/`), and both languages are updated in the same task
([decisions/0013](decisions/0013-english-by-default.md)).

## Tools

- Everything that runs as a service runs in Docker. The host needs Docker Desktop, git and
  `uv` (for the CLI).
- Python components:
  - a `uv` project (`pyproject.toml` + `uv.lock`), Python 3.12 in the images;
  - tests with `pytest`, linting and formatting with `ruff`;
  - heavy GPU frameworks are pinned to an exact version in a separate Dockerfile layer.
- Before writing code, library APIs are checked against current documentation (Context7). Model
  libraries (SAM 3, Hunyuan3D, ComfyUI) change quickly.
- Temporary files go under `.tmp/<task>/` at the repo root (gitignored). They are deleted when the
  task ends; anything left over is mentioned in the report.

## Testing and verification

- Before something is run, one sentence says what it tests.
- To say "it works":
  - the phase's done criteria must have been checked on this machine, against the real hub and
    Docker;
  - the measurement must be written in the phase's Outcome.
- Steps that could not be verified (missing weights, network, GPU) are listed separately in the
  report as "not tried"; they are never said to work.
- Docker leftovers:
  - test containers run with `--rm`;
  - test images (`:test`, `:dev`, `<none>`) are deleted when the task ends;
  - when a new version is built, `mshub-*` images tagged with old versions are pruned (never one
    used by a running container);
  - volumes that hold data (HF cache, `mshub-comfyui-venv`) are never deleted by any cleanup;
  - the final report says what was deleted and how much space was freed.

## Privacy and security

- The HF token stays on the host where `hf auth login` put it. It is never mounted into containers
  (workers run offline). It is never written to a document, code, a log or a chat.
- The hub binds only to `127.0.0.1`; it is the one holding the Docker socket.
- User images and outputs are not committed; test fixtures are synthetic or public data.

## Session routine

- At the start of a session: [README.md](README.md) → [STATUS.md](STATUS.md) →
  the active phase in [04-roadmap.md](04-roadmap.md).
- When a work step is finished, its task is checked off and [STATUS.md](STATUS.md) is updated.
  Decisions are written to `decisions/`. If a contract or the architecture changed, its document
  is updated in the same step.
- At the end of a phase, work stops and the "Outcome" is written. The next phase starts with the
  user's approval.
