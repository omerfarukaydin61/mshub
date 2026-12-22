# mshub-platform

English · [Türkçe](README.tr.md)

**mshub is a model and service hub.** It runs the ML models and services on your machine from
any folder with a single command. Each model lives in its own Docker container, starts on
demand, stays warm for a while and shuts down when idle; a single GPU is shared through a VRAM
budget.

```bash
mshub ls                                          # catalog: what is there, status, weights
mshub info sam3                                   # full help: parameters, examples
mshub run sam3 --image photo.jpg --prompt "car"   # results go to the current folder
mshub open comfyui                                # open the UI in the browser
mshub ps                                          # what is running, idle time left, VRAM
```

| Component | Role |
|---|---|
| `mshub-hub` | always-on hub: catalog, builds, lifecycle, GPU arbitration, jobs |
| `mshub-cli` | the `mshub` command (host tool) |
| `services/echo` | CPU test entry |
| `services/sam3` | SAM 3.1 segmentation |
| `services/hunyuan3d` | image → 3D (shape Hunyuan3D-2.1, texture 2.0) |
| `services/sam3d` | image + mask → 3D of the object, SAM 3D Objects (in development) |
| `services/comfyui` | runtime for an existing ComfyUI folder |
| `mshub-docs` | documentation, start here: [mshub-docs/README.md](mshub-docs/README.md) |

## Quick start

Requirements (Docker Desktop, an NVIDIA GPU, `uv`):
[mshub-docs/06-environment.md](mshub-docs/06-environment.md).

```bash
cp .env.example .env                        # edit the host paths (the ComfyUI ones are optional)
make build                                  # build and start the hub
uv tool install --editable ./mshub-cli      # the mshub command
setx MSHUB_URL http://127.0.0.1:7700        # once; then open a new terminal
make install-skill                          # let Claude sessions find mshub (optional)
mshub                                       # status: ● ready · ● startable · ● blocked
```

The hub listens on `http://127.0.0.1:7700` (localhost only).
