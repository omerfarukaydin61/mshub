# Durum

Son güncelleme: 2026-12-21

## Aktif faz

**Faz 3: CLI + yürüyen iskelet** 🟨.

## Son yapılan

- **Faz 2 bitti, commit `v0.0.3` (2026-12-21)** — ayrıntı:
  [04-yol-haritasi.md](04-yol-haritasi.md#faz-2--hub) Sonuç.
  - Hub: katalog, derleme (docker CLI + buildx), yaşam döngüsü, VRAM hakemi ve LRU
    tahliye, iş kuyruğu, boşta toplayıcı, sahiplenme, 03 §4'teki bütün uçlar.
  - 75 birim + 7 entegrasyon testi yeşil; canlı hub'da sıcak echo gidiş-dönüşü 61–74 ms.
  - 03 netleşti: hata `code`'ları ve CLI çıkış eşlemesi, `ps` biçimi, imaj adı.
- **Faz 1 bitti, commit `v0.0.2`; Faz 0 bitti, commit `v0.0.1` (2026-12-21).**
  Remote şimdilik yok (kullanıcı kararı).

## Sıradaki adım

1. Faz 3 (CLI), ilk adım: `mshub-cli` uv paketi ve `mshub ls` / `info` / `run`
   (manifestten dinamik bayraklar).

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
- Hub `/src`'yi salt-okur görür; `.env` de oradadır. `.env`'e sır girerse hub'ın onu
  okumadığından emin olunmalı.

## Açık sorular

- SAM 3 ve Hunyuan3D-2'nin tam HF repo kimlikleri ve çıkarım kütüphaneleri (?). Faz 4
  ve 6 başında doğrulanır.
