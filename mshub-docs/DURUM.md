# Durum

Son güncelleme: 2026-12-21

## Aktif faz

**Faz 1: Sözleşmeler + echo öğesi** 🟨. Faz 0 bitti; Faz 1 başladı.

## Son yapılan

- **Faz 0 bitti, ilk commit `v0.0.1` (2026-12-21)** — ayrıntı:
  [04-yol-haritasi.md](04-yol-haritasi.md#faz-0--kararlar-ve-iskelet) Sonuç.
  - Şemsiye `C:\Users\omerfarukaydin\mshub-platform`'da; öğeler `services/<ad>/` altında.
  - Hub iskeleti `127.0.0.1:7700`'de ayakta (`/healthz`).
  - GPU tabanı `pytorch/pytorch:2.16.0-cuda13.2-cudnn9-runtime` (`sm_120` doğrulandı).
  - Konteynerden Docker API'siyle GPU + host yolu bind çalışıyor.
  - Remote şimdilik yok (kullanıcı kararı).

## Sıradaki adım

1. Faz 1: manifest pydantic modeli + şema aktarımı (`make schema`).
2. `services/echo` worker'ı (FastAPI, Dockerfile, testler).
3. `sam3`, `hunyuan3d`, `comfyui` manifest taslakları; hepsi modelle doğrulanır.

## Ertelenen

- Git remote ve CI işi — kullanıcı kararı (2026-12-21): remote açılınca (Faz 7 havuzunda).

## Dikkat

- Hub Docker soketini bağlar: asla `127.0.0.1` dışına bağlanmasın.
- HF home asla bağlanmaz (içinde `token` dosyası var); yalnız `hub/` klasörü.
- ComfyUI klasörü kullanıcının canlı kurulumu. mshub orada, ComfyUI'nin kendi yazdıkları
  (çıktılar, Manager'ın kurduğu node'lar) dışında hiçbir dosyayı değiştirmemeli.
- GPU tabanı CUDA ≤ 13.3 olmalı (sürücü tavanı); 13.4/13.5 imajları çalışmaz.
- Hub `/src`'yi salt-okur görür; `.env` de oradadır. `.env`'e sır girerse hub'ın onu
  okumadığından emin olunmalı.

## Açık sorular

- SAM 3 ve Hunyuan3D-2'nin tam HF repo kimlikleri ve çıkarım kütüphaneleri (?). Faz 4
  ve 6 başında doğrulanır.
