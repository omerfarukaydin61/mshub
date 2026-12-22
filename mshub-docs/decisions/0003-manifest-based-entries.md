# 0003 — Every model/app is a component with an `mshub.yaml` manifest; the hub, not compose, builds and runs it

Date: 2026-12-21 · Status: accepted

## Context

The catalog must show every entry's help instantly, without starting a container, including
entries that have not been built yet. Adding a model must not require changing hub or CLI code.
The default of the pattern is "every component is a compose service". But compose starts
services on `up` and keeps them running, while entries have to start when a request arrives,
stop when idle and be evicted.

Options for where the description of an entry lives:
- compose service definition + labels → two descriptions (compose + help), and compose does not
  start on request;
- metadata embedded in the image → not visible before the first build;
- **a manifest file in the entry's directory**, which the hub reads from a read-only mount of the
  repo → visible before the build, a single description.

## Decision

- Every entry is a component: `services/<name>/`. It contains a Dockerfile, its own code and an
  `mshub.yaml` manifest ([03-contracts.md §1](../03-contracts.md#1-manifest-mshubyaml)).
- The hub mounts the repo read-only at `/src` and finds `services/*/mshub.yaml`. It builds the
  images itself; the build context is the entry directory.
- The hub creates entries through the Docker API; entries are not compose services. Compose only
  runs the hub and creates the `mshub` network.

## Consequences

- Adding a model = a new directory + Dockerfile + worker + manifest; the hub and CLI do not change.
- The hub reads files of other components, but only the documented manifest and the build
  context, never their code. This is a file contract, like compose's own `build.context`.
- `check_component` expects every component to be a compose service. This warning is expected for
  entries; this decision is the answer to it.
