# 0005 — Ağırlıkları kullanıcı HF cache'e indirir; öğeler salt-okur ve çevrimdışı bağlar

Tarih: 2026-12-21 · Durum: kabul edildi

## Bağlam

SAM 3 ve Hunyuan3D-2 henüz PC'de yok. Öğeler ilk kullanımda indirebilirdi; ama bu üç
sorun getirirdi:
- konteynerlerin içinde HF token'ı gerekir (SAM 3 erişimi kısıtlı bir repo);
- ilk çalıştırmanın ne kadar süreceği öngörülemez olur;
- bir konteyner ortak cache'e yazabilir hale gelir.

Kullanıcı ağırlıkları kendisi indirmeyi seçti.

## Karar

- Kullanıcı host'ta `hf download <repo>` çalıştırır; ağırlıklar varsayılan HF hub
  cache'ine (`MSHUB_MOUNT_HF_CACHE`) iner.
- Her manifest ağırlıklarını HF repo kimlikleriyle listeler. Hub:
  - `mshub ls` / `mshub info` için varlığı (boş olmayan snapshot) denetler;
  - ağırlıkları eksik bir öğeyi başlatmayı reddeder ve tam `hf download` komut(lar)ını
    cevap olarak verir.
- Öğeler yalnız `hub/` cache klasörünü salt-okur bağlar ve `HF_HUB_OFFLINE=1` ile çalışır.
  Token dosyası asla bağlanmaz.

## Sonuç

- Konteynerlerde sır yok; çalıştırmalar öngörülebilir; mshub cache'i asla değiştirmez.
- Hugging Face'te olmayan ağırlıklar ileride başka bir mekanizma ister (yeni karar).
- `mshub pull` bilerek yok.
