# Ortam

mshub'ın çalıştığı tek host. Mutlak yollar yalnız bu belgede yazılır.

## Makine

| Öğe | Değer |
|---|---|
| İşletim sistemi | Windows 11 Pro (10.0.26200) |
| Konteyner çalışma zamanı | Docker Desktop, engine 29.5.2, WSL2 arka ucu, Linux konteynerleri; `nvidia` runtime mevcut |
| GPU | NVIDIA GeForce RTX 5070 Ti, 16 GB (16303 MiB), sürücü 610.88 — Blackwell, compute capability `sm_120` |
| Host Python | 3.13 (miniconda), `uv` 0.13.1 |
| Boş disk | C: ~1,7 TB |

**GPU'nun sonucu:** `sm_120`, CUDA ≥ 12.8 için derlenmiş PyTorch ister. Daha eski imajlar
CPU'da çalışır ya da "no kernel image" hatası verir. Sürücü 610.88'in desteklediği en yüksek
CUDA: **13.3** (nvidia-smi "CUDA UMD Version") — CUDA 13.4/13.5 imajları bu sürücüde çalışmaz.

**Sabitlenen GPU taban imajı:** `pytorch/pytorch:2.16.0-cuda13.2-cudnn9-runtime` (3,5 GB).
Doğrulandı (2026-12-21, Spike A): `torch 2.16.0+cu132`, cihaz `(12, 0)`, arch listesinde
`sm_120`, GPU'da matmul çalıştı. Bir öğe başka bir taban isterse (ör. bir CUDA eklentisi
eski bir torch ister) kendi fazında gerekçesiyle sabitler. Böyle sabitleyen öğeler:

| Öğe | Torch | Gerekçe |
|---|---|---|
| `sam3` | 2.10.0+cu128 (uv, PyTorch cu128 index'i; `python:3.12` uv imajı) | `sam3`, torch 2.16'da kaldırılan `torch.jit.script`'i kullanır; Meta'nın denediği sürüm ([kararlar/0009](kararlar/0009-sam3-1-goruntu-yolu.md)) |
| `hunyuan3d` | 2.11.0+cu130 (uv, PyTorch cu130 index'i; `python:3.12` uv imajı) | upstream 2.5.1+cu124 `sm_120`'de çalışmaz; şekil (2.1) ve doku (2.0) 2.11'de canlı doğrulandı, Faz 6. Dokunun `custom_rasterizer`'ı `nvidia/cuda:13.0.2-devel-ubuntu24.04` aşamasında `TORCH_CUDA_ARCH_LIST=12.0` ile derlenir (nvcc torch'un CUDA'sıyla aynı ana sürüm). transformers < 5: 5.x DINOv2 katman adlarını değiştirdi, 2.1 checkpoint'i yüklenmez ([kararlar/0010](kararlar/0010-hunyuan3d-sekil-2-1-doku-2-0.md)) |
| `comfyui` | 2.11.0+cu130 (pip, `python:3.12-slim-trixie`) | kullanıcının Windows venv'iyle aynı sürüm; `segment-anything-2` ve `controlnet_aux` `torch.jit.script` kullanıyor; onnxruntime-gpu 1.32 CUDA 13 ister ([kararlar/0008](kararlar/0008-comfyui-mevcut-klasor.md)) |

**Hub imajındaki docker CLI:** `docker:29.5.2-cli`'dan kopyalanan `docker` + `docker-buildx`
(buildx v0.34.1). Sürüm, Docker Desktop motoruna eşit tutulur; Docker Desktop
güncellenince `mshub-hub/Dockerfile`'daki etiket de güncellenir.

**Derleme cache'i sınırı:** `~/.docker/daemon.json` → `builder.gc.defaultKeepStorage: 150GB`
(2026-12-21, kullanıcı onayıyla; Docker Desktop varsayılanı 20GB). Varsayılan sınırda GC,
comfyui'nin 7,8 GB'lık pip katmanını siliyor ve değişmemiş imaj 4–8 dk yeniden derleniyordu
(Faz 5). Doğrulama: `docker buildx inspect default` → `Reserved Space: 150GiB`. Ayar
Docker Desktop → Settings → Docker Engine'de durur; değişince motor yeniden başlar.

**Host'taki `mshub` komutu:** `uv tool install --editable ./mshub-cli` →
`C:\Users\omerfarukaydin\.local\bin\mshub.exe` (uv'nin yönettiği Python 3.12). Editable
kurulum: `mshub-cli/src`'deki değişiklik yeniden kurmadan geçerlidir; bağımlılık
değişince komut yeniden çalıştırılır. `MSHUB_URL=http://127.0.0.1:7700` Windows kullanıcı
env'idir (`setx`); yeni açılan terminaller görür.

**Agent skill'i:** `make install-skill` `mshub-cli/skill/SKILL.md`'yi
`~/.claude/skills/mshub/SKILL.md`'ye kopyalar; bu PC'deki Claude oturumları model işlerinde
mshub'ı oradan bulur (yeniden başlatmadan görünür). Kaynak repodadır; skill değişince komut
yeniden çalıştırılır. Yeni bir yetenek türü eklenince (ör. video, ses) skill açıklamasındaki
örnek listesine de eklenir.

## Host yolları

| Amaç | Yol | Env değişkeni |
|---|---|---|
| Repo (şemsiye) | `C:\Users\omerfarukaydin\mshub-platform` | `MSHUB_SRC_HOST_DIR` |
| İş sonuçları | `C:\Users\omerfarukaydin\mshub-platform\volumes\jobs` (gitignore'da) | `MSHUB_JOBS_HOST_DIR` |
| HF hub cache | `C:\Users\omerfarukaydin\.cache\huggingface\hub` | `MSHUB_MOUNT_HF_CACHE` |
| ComfyUI klasörü (kod, custom node'lar, kullanıcı verisi, girdi, çıktı) | `C:\Users\omerfarukaydin\Desktop\comfy-ui\ComfyUI` | `MSHUB_MOUNT_COMFYUI_SRC` |
| ComfyUI modelleri | `C:\Users\omerfarukaydin\Desktop\comfy-ui\ComfyUI-models` | `MSHUB_MOUNT_COMFYUI_MODELS` |
| ComfyUI iş akışları | `C:\Users\omerfarukaydin\Desktop\comfy-ui\ComfyUI-workflows` | `MSHUB_MOUNT_COMFYUI_WORKFLOWS` |

`HF_HOME` / `HF_HUB_CACHE` host'ta ayarlı değil. Bu yüzden `hf download` yukarıdaki
varsayılan cache'e yazar. Yalnız bu `hub/` klasörü (salt-okur) bağlanır. Yanında
`token` dosyası bulunan HF home asla bağlanmaz. Öğeler `HF_HUB_OFFLINE=1` ile çalışır.

**Docker API'sine verilen bind kaynağı:** Docker Desktop üç biçimi de kabul eder (2026-12-21,
Spike B; konteyner içinden docker SDK `Mount(type="bind")` + GPU device request):
`C:/Users/…` · `C:\Users\…` · `/run/desktop/mnt/host/c/Users/…`. mshub `.env`'de
`C:/Users/…` biçimini kullanır.

## Bugünkü Hugging Face cache (2026-12-20)

- **Mevcut:** `Comfy-Org/gemma-4`, `Lightricks/LTX-2.5`,
  `Lightricks/LTX-2.3-22b-IC-LoRA-Union-Control`, `depth-anything/Video-Depth-Anything-Small`.
- **Boş ya da yalnız refs:** `Kijai/sam2-safetensors`, `Tongyi-MAI/Z-Image-Turbo`,
  `google/gemma-4-E2B-it`.
- **Faz 4'te görüldü (2026-12-21):** `facebook/sam3.1` (`sam3.1_multiplex.pt`, 3,5 GB);
  `facebook/sam3` yok ([kararlar/0009](kararlar/0009-sam3-1-goruntu-yolu.md)).
- **Faz 6'da görüldü (2026-12-21):** `tencent/Hunyuan3D-2.1` tam (30 dosya, 14,9 GB; yarım
  indirme artıkları silindi). `tencent/Hunyuan3D-2` iniyor; öğe yalnız
  `hunyuan3d-paint-v2-0/` ve `hunyuan3d-delight-v2-0/`'ı kullanır
  ([kararlar/0010](kararlar/0010-hunyuan3d-sekil-2-1-doku-2-0.md)).

## ComfyUI klasörü

- `ComfyUI/`, `comfyanonymous/ComfyUI`'nin bir git klonudur (commit `9d1abc0`,
  2026-12-09). İçinde bir Windows `.venv`'i var; mshub onu kullanmaz.
- Custom node'lar: ComfyUI-KJNodes, ComfyUI-Manager, ComfyUI-VideoHelperSuite,
  ComfyUI-segment-anything-2, comfyui_controlnet_aux.
- `extra_model_paths.yaml`, modeller klasörünü bir Windows yoluyla gösterir. Konteyner
  bunun yerine kendi yapılandırma dosyasını kullanır; bu dosyaya dokunulmaz.
- `ComfyUI-workflows/` içinde `video_wan2_2_14B_animate.json` var.
- Windows ComfyUI'si ile mshub'ınkini aynı anda çalıştırmak 8188 portunda çakışır.

## Portlar

| Port (127.0.0.1) | Kullanım |
|---|---|
| `MSHUB_HUB_PORT` (7700) | hub API'si |
| 8188 | comfyui arayüzü |
