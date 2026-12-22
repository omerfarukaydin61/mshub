# 0013 — The repo is in English; READMEs and docs are also available in Turkish

Date: 2026-12-22 · Status: accepted

## Context

The repo is now public. The docs, code comments, and CLI and hub messages were in Turkish (0001);
someone who does not know Turkish could neither read nor install the repo.

## Decision

Requested by the user (2026-12-22).

- **English, single language:** code comments and docstrings, tests, CLI and hub messages,
  manifest texts, comments in configuration files, the agent skill, `CLAUDE.md`.
- **Bilingual, English by default:** READMEs (`README.md` + `README.tr.md`) and
  `mshub-docs` (English at its root, Turkish under `tr/`, with its own file names).
- Both languages are updated in the same task. If they conflict, the English version wins.
- Commit messages stay in Turkish.

## Alternatives

- Language selection in the CLI: some messages are produced by the hub and some by the
  manifest; a selection would need translation tables in three places and two languages in
  every new entry. Not done.
- Making only the README bilingual: the Turkish docs would be deleted. Not done.

## Consequences

- This record replaces the "docs in Turkish" part of 0001.
- Every task that changes docs touches two files.
- `check_docs.py` recognizes Turkish headings; it runs only on `mshub-docs/tr`.
