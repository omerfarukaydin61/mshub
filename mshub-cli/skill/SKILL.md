---
name: mshub
description: The `mshub` CLI, which runs the local ML models on this machine in Docker. Use it when a model job on a file is requested (image segmentation / masks, a 3D mesh from an image, a ComfyUI workflow and the others in the catalog) or when the user mentions mshub, the hub or a "local model".
---

# mshub

`mshub` works from any folder. The hub at `MSHUB_URL` (user env, already set) starts the model
when a request arrives, loads it onto the GPU, does the job and writes the result to the current
folder. The catalog grows: always learn which models exist, and their flags, from the CLI.

## Workflow

1. **`mshub`** → status table. The label in the Status column says what a plain call would do
   right now (colored in a terminal; in a pipe only the label is visible, so decide by the label):
   - **ready**: running, the job is processed at once.
   - **startable**: starts cold; with large models the first job takes minutes. The reason
     ("stops idle sam3") says that another model will be shut down; this is normal.
   - **blocked**: pass the reason on to the user and stop there. Downloading weights, and closing
     the user's open app with `--evict`, are the user's decisions.
2. **Pick a model:** `mshub docs` gives the whole catalog (descriptions, tags, parameters) as one
   markdown document; `mshub info <name>` gives a single entry. Choose the model that fits the
   job from the descriptions and tags; the help states the parameter language (e.g. an English
   prompt).
3. **`mshub run <name> --<param> VALUE … --out <dir> --json`**
   - Give file parameters a path; the CLI uploads the file. `--out` is created if missing.
   - Do not put a timeout on the command for a cold start; if it will take long, run it in the
     background.
   - stderr gets one line per state change (`sam3: starting — …`); stdout gets the `--json`
     result: `{"job": …, "out": <folder>, "files": [<files>]}`. Paths are absolute and
     `/`-separated, readable from any directory.
   - The result never overwrites old files: on a conflict it is extracted under
     `<out>/<name>-<short-id>/`. Read the files from `files`.
4. **The exit code** tells the outcome:

   | Code | Meaning | What to do |
   |---|---|---|
   | 0 | done | use `files` |
   | 2 | flag / parameter error | check `mshub run <name> --help`, fix it |
   | 3 | cannot reach the hub | tell the user (the hub is started with `make up` in `mshub-platform`) |
   | 4 | admission: weights, VRAM or a mount missing | pass the error's hint on to the user |
   | 5 | job failed | read the message; if needed `mshub logs <name>` |

## Left to the user

`mshub build`, `mshub stop`, `--evict`, and starting or stopping `comfyui` affect the user's
open work: run these only when the user asks. The hub does not see programs that use the GPU
outside mshub (games, Windows applications), so a green or orange entry can still run slowly.
