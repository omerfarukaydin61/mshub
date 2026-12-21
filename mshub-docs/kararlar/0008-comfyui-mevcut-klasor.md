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
  - `python:3.12` + torch 2.11.0 / torchvision 0.26.0 / torchaudio 2.11.0, CUDA 13.0 derlemesi
    (cu130). Sürüm, kullanıcının Windows venv'inde çalışan sürümdür. CUDA 13 derlemesi iki
    sebeple seçildi: `controlnet_aux`'un kurduğu onnxruntime-gpu 1.32 CUDA 13 kütüphanelerini
    ister (cu128'de DWPose sessizce CPU'ya düştü); ComfyUI `sm_120`'de CUDA < 13 için yavaşlık
    uyarısı verir. Ortak 2.16 tabanı değil: `segment-anything-2` ve `controlnet_aux` 2.16'da
    kaldırılan `torch.jit.script`'i kullanıyor;
  - ComfyUI node'larının sık ihtiyaç duyduğu sistem kütüphaneleri (git, ffmpeg, libgl1,
    libglib2.0-0);
  - içinde ComfyUI kodu yok.
- ComfyUI klasörü okuma-yazma bağlanır (`MSHUB_MOUNT_COMFYUI_SRC`). Böylece ComfyUI-Manager
  node kurabilir ve çıktılar bugünkü yerlerine düşer. Modeller klasörü salt-okur bağlanır
  (`MSHUB_MOUNT_COMFYUI_MODELS`). İş akışları klasörü de salt-okur bağlanır
  (`MSHUB_MOUNT_COMFYUI_WORKFLOWS`): `user/default/workflows/ComfyUI-workflows` olarak arayüzün
  iş akışı listesinde görünür; yeni iş akışları yine `user/default/workflows`'a kaydedilir.
- Entrypoint `mshub-comfyui-venv` adlı volume'da bir venv tutar:
  - `--system-site-packages` ile; torch imajdan gelir, bir kısıt dosyası onu sabitler;
  - ComfyUI'nin ve her etkin custom node'un `requirements.txt`'sini yalnız içerik hash'i
    değişince kurar;
  - kurulum **pip** iledir: uv, sistem site-packages'ı kurulu saymaz ve torch'u venv'e
    yeniden indirirdi.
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
