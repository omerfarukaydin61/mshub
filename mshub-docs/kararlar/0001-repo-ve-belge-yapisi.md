# 0001 — `mshub-platform/` tek şemsiye repo; belgeler `mshub-docs/` altında, Türkçe

Tarih: 2026-12-21 · Durum: kabul edildi

## Bağlam

mshub şu parçalardan oluşur: bir hub, bir host CLI'ı ve model/uygulama başına birer
dizin. Her birinin kendi bağımlılıkları ve imajı var. Bunlar sık sık birlikte değişir:
bir manifest alanı hub'a, CLI'a ve her öğeye dokunur. Ayrı repolar tek bir değişikliği
birçok commit'e bölerdi. Kullanıcının diğer platformları masaüstünde
`<prefix>-platform/` şemsiyeleri olarak, Türkçe belgelerle duruyor. Kullanıcı bu proje
için de aynı biçimi, ama ev dizininde ve öğeleri tek bir klasörde toplanmış olarak istedi.

## Karar

- `C:\Users\omerfarukaydin\mshub-platform` tek git reposudur (şemsiye). Bileşenler kendi
  `.git`'i olmayan alt dizinlerdir:
  - platformun kendi parçaları kökte: `mshub-hub/`, `mshub-cli/`, `mshub-docs/`;
  - hub'ın sunduğu öğeler tek klasörde: `services/<ad>/` (kullanıcı isteği; kökte
    öğe başına bir `mshub-<ad>/` dizini birikmesin).
- Repo kökü yalnız orkestrasyonu tutar: compose, env şablonları, `versions.env`,
  Makefile, CLAUDE.md, README. İş kodu yalnız bileşen dizinlerinde yaşar.
- Bileşenler yalnız [03-sozlesmeler.md](../03-sozlesmeler.md)'deki yüzeylerden konuşur;
  birbirinin kodunu import etmez.
- `mshub-docs/`, modular-platform şablon biçiminde ve Türkçe tek belge kaynağıdır.
  Bileşen README'leri yalnız rol, çalıştırma, env tablosu ve uçları anlatır.

## Sonuç

- Tek `git clone` sistemin tamamını getirir. Bir sözleşme değişikliği tüm taraflarıyla
  tek commit'te olur.
- Bileşenlerin bağımsızlığını git sınırları değil sözleşmeler korur.
- `check_docs.py` belgeleri değiştirilmeden doğrular.
