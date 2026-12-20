# 0008 — ComfyUI masaüstündeki mevcut klasörden bağlanarak çalışır; imaj yalnız çalışma ortamını verir

Tarih: 2026-12-21 · Durum: kabul edildi

## Bağlam

Kullanıcının zaten bir `Desktop/comfy-ui/ComfyUI` klasörü var (git klonu + 5 custom node
+ kullanıcı verisi), ayrı bir modeller klasörü de var. Bunları bir Windows `.venv`'iyle
kullanıyor. Seçenekler:

| Seçenek | Bedeli |
|---|---|
| İmaj kendi ComfyUI'sini klonlar | farklı node'ları ve ayarları olan ikinci bir ComfyUI; kullanıcının işi orada yok |
| Klasörü derleme bağlamına kopyalamak | GB'larca kopya, eskir, derleme bağlamı öğe dizini dışında |
| **Klasörü bağlamak; imaj = CUDA/PyTorch çalışma ortamı** | ComfyUI'nin ve custom node'ların Python bağımlılıkları derlemede değil açılışta kurulmalı |

## Karar

- `mshub-comfyui` imajı (`services/comfyui`):
  - sabitlenmiş CUDA 12.8+ PyTorch tabanı;
  - ComfyUI node'larının sık ihtiyaç duyduğu sistem kütüphaneleri;
  - içinde ComfyUI kodu yok.
- ComfyUI klasörü okuma-yazma bağlanır (`MSHUB_MOUNT_COMFYUI_SRC`). Böylece ComfyUI-Manager
  node kurabilir ve çıktılar bugünkü yerlerine düşer. Modeller klasörü salt-okur bağlanır
  (`MSHUB_MOUNT_COMFYUI_MODELS`).
- Entrypoint `mshub-comfyui-venv` adlı volume'da bir venv tutar:
  - `--system-site-packages` ile; torch imajdan gelir;
  - ComfyUI'nin ve her custom node'un `requirements.txt`'sini yalnız içerik hash'i
    değişince kurar.
- İmajın kendi `extra_model_paths.yaml`'ı (`--extra-model-paths-config` ile verilir)
  bağlı modelleri gösterir. Klasördeki Windows dosyasına dokunulmaz.
- Klasördeki `.venv` yok sayılır. `PYTHONDONTWRITEBYTECODE=1`, kullanıcının klasörüne
  cache yazılmasını önler.

## Sonuç

- Docker'ın içinde ve dışında aynı ComfyUI, node'lar ve iş akışları.
- Bir node değişikliğinden sonraki ilk açılış yavaştır (pip install); sonrakiler hızlı.
- Bağımlılıkları imajın torch'uyla çakışan bir custom node venv'i bozabilir.
  `mshub build comfyui --clean` volume'u silip yeniden kurar.
- Bind-mount edilmiş Windows klasörleri yerel Linux depolamasından yavaştır (?); Faz 5'te
  ölçülür.
