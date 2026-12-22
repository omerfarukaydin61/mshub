# Ortam

mshub'ın çalıştığı host'tan istenenler. Host'a özel mutlak yollar repoya yazılmaz; yalnız
gitignore'daki `.env`'dedir.

## Gerekenler

| Öğe | İstenen | Denendiği |
|---|---|---|
| İşletim sistemi | Windows 11 | Windows 11 Pro |
| Konteyner çalışma zamanı | Docker Desktop (WSL2 arka ucu, Linux konteynerleri), `nvidia` runtime | engine 29.5.2 |
| GPU | tek NVIDIA kartı; bütçe `MSHUB_VRAM_BUDGET_GB` (kartın belleğinden ~1 GB az) | RTX 5070 Ti, 16 GB, sürücü 610.88 |
| Docker VM'inin RAM'i | GPU öğeleri modelleri RAM'de bekletir | 24 GB |
| Host araçları | git, GNU make (Git Bash ile), `uv`, `hf` | `uv` 0.13.1 |
| Disk | GPU imajı başına 9–17 GB + ağırlıklar | — |

**GPU nesli:** RTX 50 (Blackwell, `sm_120`) CUDA ≥ 12.8 için derlenmiş PyTorch ister; daha
eski imajlar CPU'da çalışır ya da "no kernel image" hatası verir. Bu repodaki öğeler o
derlemeleri kullanır. Kendi derlediğimiz CUDA eklentileri (`hunyuan3d`, `sam3d`) RTX 20, 30,
40 ve 50 için derlenir (`TORCH_CUDA_ARCH_LIST`); canlı deneme yalnız RTX 5070 Ti'de yapıldı.

**Sürücü:** `nvidia-smi`'nin gösterdiği CUDA sürümü, imajların CUDA'sından küçük olmamalı.
Öğeler CUDA 12.8 ve 13.0 kullanır. Denenen sürücünün (610.88) tavanı 13.3'tür.

**Sabitlenen GPU taban imajı:** `pytorch/pytorch:2.16.0-cuda13.2-cudnn9-runtime` (3,5 GB).
Doğrulandı (2026-12-21, Spike A): `torch 2.16.0+cu132`, cihaz `(12, 0)`, arch listesinde
`sm_120`, GPU'da matmul çalıştı. Bir öğe başka bir taban isterse (ör. bir CUDA eklentisi
eski bir torch ister) kendi fazında gerekçesiyle sabitler. Böyle sabitleyen öğeler:

| Öğe | Torch | Gerekçe |
|---|---|---|
| `sam3` | 2.10.0+cu128 (uv, PyTorch cu128 index'i; `python:3.12` uv imajı) | `sam3`, torch 2.16'da kaldırılan `torch.jit.script`'i kullanır; Meta'nın denediği sürüm ([kararlar/0009](kararlar/0009-sam3-1-goruntu-yolu.md)) |
| `hunyuan3d` | 2.11.0+cu130 (uv, PyTorch cu130 index'i; `python:3.12` uv imajı) | upstream 2.5.1+cu124 `sm_120`'de çalışmaz; şekil (2.1) ve doku (2.0) 2.11'de canlı doğrulandı, Faz 6. Dokunun `custom_rasterizer`'ı `nvidia/cuda:13.0.2-devel-ubuntu24.04` aşamasında derlenir (nvcc torch'un CUDA'sıyla aynı ana sürüm). transformers < 5: 5.x DINOv2 katman adlarını değiştirdi, 2.1 checkpoint'i yüklenmez ([kararlar/0010](kararlar/0010-hunyuan3d-sekil-2-1-doku-2-0.md)) |
| `sam3d` | 2.8.0+cu128 (uv, PyTorch cu128 index'i; `python:3.12` uv imajı) | kaolin'in hazır paketi olan en yeni torch; pytorch3d ve gsplat `nvidia/cuda:12.8.1-devel-ubuntu24.04` aşamasında derlenir ([kararlar/0012](kararlar/0012-sam3d-objects.md)) |
| `comfyui` | 2.11.0+cu130 (pip, `python:3.12-slim-trixie`) | yaygın custom node'larla denenen sürüm; `segment-anything-2` ve `controlnet_aux` `torch.jit.script` kullanıyor; onnxruntime-gpu 1.32 CUDA 13 ister ([kararlar/0008](kararlar/0008-comfyui-mevcut-klasor.md)) |

**Hub imajındaki docker CLI:** `docker:29.5.2-cli`'dan kopyalanan `docker` + `docker-buildx`
(buildx v0.34.1). Sürüm, Docker Desktop motoruna eşit tutulur; Docker Desktop
güncellenince `mshub-hub/Dockerfile`'daki etiket de güncellenir.

**Derleme cache'i sınırı (önerilen):** `~/.docker/daemon.json` →
`builder.gc.defaultKeepStorage: 150GB` (Docker Desktop varsayılanı 20GB). Varsayılan sınırda GC,
comfyui'nin 7,8 GB'lık pip katmanını siliyor ve değişmemiş imaj 4–8 dk yeniden derleniyordu
(Faz 5). Doğrulama: `docker buildx inspect default` → `Reserved Space: 150GiB`. Ayar
Docker Desktop → Settings → Docker Engine'de durur; değişince motor yeniden başlar.

**Host'taki `mshub` komutu:** `uv tool install --editable ./mshub-cli` →
`~/.local/bin/mshub.exe` (uv'nin yönettiği Python 3.12). Editable
kurulum: `mshub-cli/src`'deki değişiklik yeniden kurmadan geçerlidir; bağımlılık
değişince komut yeniden çalıştırılır. `MSHUB_URL=http://127.0.0.1:7700` Windows kullanıcı
env'idir (`setx`); yeni açılan terminaller görür.

**Agent skill'i:** `make install-skill` `mshub-cli/skill/SKILL.md`'yi
`~/.claude/skills/mshub/SKILL.md`'ye kopyalar; bu PC'deki Claude oturumları model işlerinde
mshub'ı oradan bulur (yeniden başlatmadan görünür). Kaynak repodadır; skill değişince komut
yeniden çalıştırılır. Yeni bir yetenek türü eklenince (ör. video, ses) skill açıklamasındaki
örnek listesine de eklenir.

## Host yolları

Hepsi `.env`'de, `C:/Users/…` biçiminde:

| Amaç | Env değişkeni |
|---|---|
| Repo (şemsiye) | `MSHUB_SRC_HOST_DIR` |
| İş sonuçları (`./volumes/jobs`, gitignore'da) | `MSHUB_JOBS_HOST_DIR` |
| HF hub cache | `MSHUB_MOUNT_HF_CACHE` |
| ComfyUI klasörü (kod, custom node'lar, kullanıcı verisi, girdi, çıktı); isteğe bağlı | `MSHUB_MOUNT_COMFYUI_SRC` |
| ComfyUI modelleri; isteğe bağlı | `MSHUB_MOUNT_COMFYUI_MODELS` |
| ComfyUI iş akışları; isteğe bağlı | `MSHUB_MOUNT_COMFYUI_WORKFLOWS` |

`hf download`'ın varsayılan cache'i `~/.cache/huggingface/hub`'dır; host'ta `HF_HOME` ya da
`HF_HUB_CACHE` ayarlıysa `MSHUB_MOUNT_HF_CACHE` o klasörü göstermelidir. Yalnız bu `hub/`
klasörü (salt-okur) bağlanır. Yanında `token` dosyası bulunan HF home asla bağlanmaz. Öğeler
`HF_HUB_OFFLINE=1` ile çalışır. Hangi ağırlıkların gerektiğini ve indirme komutlarını
`mshub info <ad>` söyler.

**Docker API'sine verilen bind kaynağı:** Docker Desktop üç biçimi de kabul eder (2026-12-21,
Spike B; konteyner içinden docker SDK `Mount(type="bind")` + GPU device request):
`C:/Users/…` · `C:\Users\…` · `/run/desktop/mnt/host/c/Users/…`. mshub `.env`'de
`C:/Users/…` biçimini kullanır.

## ComfyUI klasörü

- ComfyUI kullanılmayacaksa üç `MSHUB_MOUNT_COMFYUI_*` boş bırakılır: `comfyui` "açılamaz"
  görünür, diğer öğeler çalışır. Kullanılacaksa üçü de doldurulur.
- `MSHUB_MOUNT_COMFYUI_SRC`, `comfyanonymous/ComfyUI`'nin bir git klonudur. İçinde bir
  Windows `.venv`'i varsa mshub onu kullanmaz.
- Klasördeki `extra_model_paths.yaml`'a dokunulmaz; konteyner kendi yapılandırma dosyasını
  kullanır.
- Windows ComfyUI'si ile mshub'ınkini aynı anda çalıştırmak 8188 portunda çakışır.

## Portlar

| Port (127.0.0.1) | Kullanım |
|---|---|
| `MSHUB_HUB_PORT` (7700) | hub API'si |
| 8188 | comfyui arayüzü |
