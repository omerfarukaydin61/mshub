# 0001 — `mshub-platform/` is a single umbrella repo; docs live under `mshub-docs/`, in Turkish

Date: 2026-12-21 · Status: accepted (language part superseded by [0013](0013-english-by-default.md))

## Context

mshub consists of a hub, a host CLI and one directory per model/app. Each has its own
dependencies and image. They often change together: a manifest field touches the hub, the CLI
and every entry. Separate repos would split a single change into many commits. The user's other
platforms are kept as `<prefix>-platform/` umbrellas with Turkish docs. The user wanted the same
form for this project, but with the entries collected in a single folder.

## Decision

- `mshub-platform/` is a single git repo (the umbrella). Components are subdirectories without
  their own `.git`:
  - the platform's own parts at the root: `mshub-hub/`, `mshub-cli/`, `mshub-docs/`;
  - the entries the hub serves in one folder: `services/<name>/` (user request; so that the root
    does not collect one `mshub-<name>/` directory per entry).
- The repo root holds only orchestration: compose, env templates, `versions.env`,
  Makefile, CLAUDE.md, README. Business code lives only in the component directories.
- Components talk only over the surfaces in [../03-contracts.md](../03-contracts.md); they do not
  import each other's code.
- `mshub-docs/` is the single source of documentation, in the modular-platform template format
  and in Turkish. Component READMEs cover only the role, how to run, the env table and the
  endpoints.

## Consequences

- One `git clone` brings the whole system. A contract change lands in a single commit with all
  its sides.
- Contracts, not git boundaries, protect the independence of the components.
- `check_docs.py` validates the docs without modification.
