# Durum

Son güncelleme: 2026-12-21

## Aktif faz

**Faz 2: Hub** 🟨. Faz 1 bitti (`v0.0.2`); kullanıcı Faz 2'yi onayladı (2026-12-21).

## Son yapılan

- **Faz 1 bitti, commit `v0.0.2` (2026-12-21)** — ayrıntı:
  [04-yol-haritasi.md](04-yol-haritasi.md#faz-1--sözleşmeler--echo-öğesi) Sonuç.
  - Manifest pydantic modeli + doğrulayıcı + JSON Schema; `services/echo` worker'ı;
    `sam3`, `hunyuan3d`, `comfyui` manifest taslakları.
- **Faz 0 bitti, ilk commit `v0.0.1` (2026-12-21).** Remote şimdilik yok (kullanıcı kararı).

## Sıradaki adım

1. Faz 2 (hub), ilk adım: config modülü ve katalog (manifest keşfi, ağırlık ve imaj durumu).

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
