# 0013 — Repo İngilizce; README'ler ve belgeler Türkçe de okunur

Tarih: 2026-12-22 · Durum: kabul edildi

## Bağlam

Repo artık herkese açık. Belgeler, kod yorumları, CLI ve hub mesajları Türkçeydi (0001);
Türkçe bilmeyen biri repoyu ne okuyabiliyor ne kurabiliyordu.

## Karar

Kullanıcı istedi (2026-12-22).

- **İngilizce, tek dil:** kod yorumları ve docstring'ler, testler, CLI ve hub mesajları,
  manifest metinleri, yapılandırma dosyalarının yorumları, agent skill'i, `CLAUDE.md`.
- **İki dilli, varsayılan İngilizce:** README'ler (`README.md` + `README.tr.md`) ve
  `mshub-docs` (İngilizcesi kökte, Türkçesi `tr/` altında, kendi dosya adlarıyla).
- İki dil aynı işte güncellenir. Çelişirse İngilizcesi geçerlidir.
- Commit mesajları Türkçe kalır.

## Seçenekler

- CLI'a dil seçimi: mesajların bir kısmını hub, bir kısmını manifest üretir; seçim üç yerde
  çeviri tablosu ve her yeni öğede iki dil isterdi. Yapılmadı.
- Yalnız README'yi iki dilli yapmak: Türkçe belgeler silinirdi. Yapılmadı.

## Sonuç

- 0001'in "belgeler Türkçe" kısmının yerini bu kayıt alır.
- Belge değiştiren her iş iki dosyaya dokunur.
- `check_docs.py` Türkçe başlıkları tanır; yalnız `mshub-docs/tr` üzerinde koşar.
