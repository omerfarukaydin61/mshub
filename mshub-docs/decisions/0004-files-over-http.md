# 0004 — Input/output files travel over HTTP (upload → job → zip result)

Date: 2026-12-21 · Status: accepted

## Context

`mshub run` is called from any folder on any drive. Containers cannot see host files unless they
are mounted. There were two options:

| Option | Cost |
|---|---|
| Mount all drives into every entry and translate paths | fast for large files; but broad disk access and a fragile Windows ↔ Linux path mapping |
| Send the bytes | every input is copied |

## Decision

The user's choice:
- the CLI uploads file parameters to the hub as multipart;
- the hub forwards them to the worker; the worker returns a zip;
- the hub stores the zip in its own jobs directory;
- the CLI downloads it and extracts it into `--out` (default: the current folder).

Entries do not mount user folders. Apps such as ComfyUI mount only their own configured
folders.

## Consequences

- It works from any path; entries are isolated from the user's disks.
- Every input is copied twice (CLI → hub → worker). This is not a problem for images and short
  clips; large videos may need another way later (then a new decision).
- The hub needs disk space for results and a retention cleaner (`MSHUB_JOB_RETENTION`).
