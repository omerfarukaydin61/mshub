# Durum

Son güncelleme: 2026-12-21

## Aktif faz

**Faz 5: comfyui öğesi** 🟨. Kullanıcı onayladı (2026-12-21); görevler ayrıntılandırılıyor.

## Son yapılan

- **Faz 4 bitti, commit `v0.0.5` (2026-12-21)** — ayrıntı:
  [04-yol-haritasi.md](04-yol-haritasi.md#faz-4--sam3-öğesi) Sonuç.
  - Cache'te `facebook/sam3.1` vardı. Karar 0009: resmi `sam3` paketinin görüntü yolu,
    noktasız (kullanıcı seçti); torch 2.10.0+cu128.
  - `services/sam3` worker'ı, manifest, 19 test. Canlı: soğuk 39–52 sn, sıcak ek yük
    560–620 ms, tepe VRAM ≈ 5,5 GB, boşta kalınca VRAM boşaldı.
  - Ölçerken: hub'da tek öğe durumu 310 → 40 ms (`image_exists`); CLI yoklaması
    hızlandı; CLI'ın `NUL`'a `--help` kodlama hatası düzeldi.
- **Faz 3 bitti, commit `v0.0.4` (2026-12-21)** — ayrıntı:
  [04-yol-haritasi.md](04-yol-haritasi.md#faz-3--cli--yürüyen-iskelet) Sonuç.
  - `mshub` host'a kuruldu (`uv tool install --editable`), `MSHUB_URL` kullanıcı env'i.
  - Bütün komutlar; manifestten bayraklar; üzerine yazmayan sonuç açma; hata → çıkış kodu.
  - Hub'a log akışı (`?follow=true`). CLI 31 + hub 76 test yeşil; kriterler canlı
    doğrulandı.
- **Faz 2 bitti, commit `v0.0.3` (2026-12-21)** — ayrıntı:
  [04-yol-haritasi.md](04-yol-haritasi.md#faz-2--hub) Sonuç.
  - Hub: katalog, derleme (docker CLI + buildx), yaşam döngüsü, VRAM hakemi ve LRU
    tahliye, iş kuyruğu, boşta toplayıcı, sahiplenme, 03 §4'teki bütün uçlar.
  - 75 birim + 7 entegrasyon testi yeşil; canlı hub'da sıcak echo gidiş-dönüşü 61–74 ms.
  - 03 netleşti: hata `code`'ları ve CLI çıkış eşlemesi, `ps` biçimi, imaj adı.
- **Faz 1 bitti, commit `v0.0.2`; Faz 0 bitti, commit `v0.0.1` (2026-12-21).**
  Remote şimdilik yok (kullanıcı kararı).

## Sıradaki adım

1. Faz 5: ComfyUI klasörünü (sürüm, custom node'lar, gereksinimler, modeller) incele;
   görevleri ayrıntılandır.

## Ertelenen

- Git remote ve CI işi — kullanıcı kararı (2026-12-21): remote açılınca (Faz 7 havuzunda).

## Dikkat

- Hub Docker soketini bağlar: asla `127.0.0.1` dışına bağlanmasın.
- HF home asla bağlanmaz (içinde `token` dosyası var); yalnız `hub/` klasörü.
- ComfyUI klasörü kullanıcının canlı kurulumu. mshub orada, ComfyUI'nin kendi yazdıkları
  (çıktılar, Manager'ın kurduğu node'lar) dışında hiçbir dosyayı değiştirmemeli.
- GPU tabanı CUDA ≤ 13.3 olmalı (sürücü tavanı); 13.4/13.5 imajları çalışmaz.
- Docker Desktop güncellenirse `mshub-hub/Dockerfile`'daki `docker:<sürüm>-cli` etiketi de
  motor sürümüne çekilir (06-ortam).
- Çalışan öğeye sonradan verilen `--keep` yalnız bellekte durur; hub yeniden başlarsa
  konteynerin oluşturma anındaki boşta süresi geri gelir.
- `sam3` imajı ortak torch tabanını kullanmaz (karar 0009). `sam3` commit'i değişirse
  3.1 checkpoint'inin anahtar uyumu yeniden denetlenir (worker uymazsa açılışta çıkar).
- Hub `/src`'yi salt-okur görür; `.env` de oradadır. `.env`'e sır girerse hub'ın onu
  okumadığından emin olunmalı.

## Açık sorular

- Hunyuan3D-2'nin tam HF repo kimliği ve çıkarım kütüphanesi (?). Faz 6 başında doğrulanır.
