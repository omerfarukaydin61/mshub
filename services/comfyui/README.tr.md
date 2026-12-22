# services/comfyui

[English](README.md) · Türkçe

ComfyUI çalışma ortamı. Host'taki mevcut ComfyUI klasörünü (kod, custom node'lar, iş
akışları, çıktılar) ve model klasörünü konteynere bağlar; arayüzü `127.0.0.1:8188`'de açar.
Seçim ve gerekçe: [../../mshub-docs/tr/kararlar/0008-comfyui-mevcut-klasor.md](../../mshub-docs/tr/kararlar/0008-comfyui-mevcut-klasor.md).

Tür: **uygulama öğesi**. Compose servisi değildir: hub `mshub.yaml`'a göre derler, başlatır ve
durdurur. İmaj ve konteyner adı `mshub-comfyui`
([../../mshub-docs/tr/kararlar/0003-manifest-tabanli-ogeler.md](../../mshub-docs/tr/kararlar/0003-manifest-tabanli-ogeler.md)).

## Çalıştırma

```bash
mshub info comfyui
mshub open comfyui              # konteyneri açar, hazır olunca tarayıcıda 127.0.0.1:8188
mshub stop comfyui              # uygulamalar boşta kendiliğinden kapanmaz
mshub build comfyui --clean     # bağımlılıklar bozulunca: venv volume'u silinir, yeniden kurulur
```

## Yapı

| Dosya | İş |
|---|---|
| `Dockerfile` | `python:3.12-slim-trixie` + git, ffmpeg, libgl1, libglib2.0-0; torch üçlüsü; torch sürümlerini `/etc/mshub/constraints.txt`'e yazar |
| `requirements-image.txt` | torch 2.11.0, torchvision 0.26.0, torchaudio 2.11.0 — PyTorch cu130 index'i |
| `entrypoint.py` | `/venv`'i (sistem paketlerini gören venv) kurar, bağımlılıkları kurar, ComfyUI'yi başlatır |
| `extra_model_paths.yaml` | ComfyUI'nin standart model klasörlerini `/models` altına yönlendirir |
| `mshub.yaml` | manifest: bağlar, port, VRAM, arayüz |

Açılışta `entrypoint.py`:
1. `ComfyUI/requirements.txt` ve etkin her custom node'un `requirements.txt`'inden (adı `.`
   ya da `__` ile başlamayan dizinler) bir parmak izi çıkarır;
2. parmak izi `/venv`'deki damgayla aynıysa kurulumu atlar; değilse `pip install -c
   constraints.txt -r …` ile kurar. Constraints torch üçlüsünü imajdaki sürümde tutar;
3. `main.py --listen 0.0.0.0 --port $MSHUB_WORKER_PORT --extra-model-paths-config …` çalıştırır.

Kurulum `pip` ile yapılır, `uv` ile değil: `uv pip`, `--system-site-packages` venv'inde sistem
torch'unu kurulu saymaz ve yeniden indirir.

Konteyner root olarak çalışır: bağlı Windows klasörüne ComfyUI'nin kendi yazdıkları (çıktılar,
Manager'ın kurduğu node'lar) için sahiplik eşlemesi gerekmez, Docker Desktop bağı zaten
kullanıcı adına yazar.

## Bağlar

Üç host yolu `.env`'den gelir ve bu öğe için üçü de gerekir; biri boşsa `mshub ls` comfyui'yi
`blocked` gösterir, platformun geri kalanı çalışır.

| Kaynak | Hedef | Kip | Not |
|---|---|---|---|
| `comfyui_src` (`.env`'de `MSHUB_MOUNT_COMFYUI_SRC`) | `/opt/ComfyUI` | rw | ComfyUI yalnız kendi dosyalarını yazar: `output/`, `input/`, `user/`, `custom_nodes/` |
| `comfyui_models` (`MSHUB_MOUNT_COMFYUI_MODELS`) | `/models` | ro | |
| `comfyui_workflows` (`MSHUB_MOUNT_COMFYUI_WORKFLOWS`) | `/opt/ComfyUI/user/default/workflows/ComfyUI-workflows` | ro | arayüzün iş akışı listesinde `ComfyUI-workflows/` olarak görünür. Docker bağlama noktası olarak Windows'taki `user/default/workflows` altında boş bir `ComfyUI-workflows` klasörü açar |
| volume `mshub-comfyui-venv` | `/venv` | rw | Linux bağımlılıkları ve pip cache'i; `--clean` siler |

Windows klasöründeki `.venv` konteynerde kullanılmaz. ComfyUI klasöründeki Windows
`extra_model_paths.yaml`'ı (`C:/…` base_path) Linux'ta var olmayan bir yola çözülür ve
zararsızdır; asıl yönlendirme imajdaki dosyadandır.

## Ortam değişkenleri

Hub, konteyneri oluştururken manifestten verir.

| Değişken | Örnek | Açıklama |
|---|---|---|
| `MSHUB_WORKER_PORT` | `8188` | ComfyUI'nin dinlediği port (manifest `port`) |
| `PYTHONDONTWRITEBYTECODE` | `1` | bağlı klasöre `__pycache__` yazılmaz |

## Uçlar

- `GET /` — ComfyUI arayüzü; hub'ın hazır olma yoklaması da buraya
  ([03-sozlesmeler.md §3](../../mshub-docs/tr/03-sozlesmeler.md)).
