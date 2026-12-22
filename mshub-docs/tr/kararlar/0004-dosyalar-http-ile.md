# 0004 — Girdi/çıktı dosyaları HTTP ile taşınır (yükle → iş → zip sonuç)

Tarih: 2026-12-21 · Durum: kabul edildi

## Bağlam

`mshub run` herhangi bir sürücüdeki herhangi bir klasörden çağrılır. Konteynerler host
dosyalarını bağlanmadıkça göremez. İki seçenek vardı:

| Seçenek | Bedeli |
|---|---|
| Bütün sürücüleri her öğeye bağlayıp yolları çevirmek | büyük dosyalarda hızlı; ama geniş disk erişimi ve kırılgan Windows ↔ Linux yol eşlemesi |
| Baytları göndermek | her girdi kopyalanır |

## Karar

Kullanıcı seçti:
- CLI dosya parametrelerini multipart olarak hub'a yükler;
- hub onları worker'a iletir; worker bir zip döner;
- hub zip'i kendi işler dizininde saklar;
- CLI onu indirip `--out`'a (varsayılan: bulunulan klasör) açar.

Öğeler kullanıcı klasörü bağlamaz. ComfyUI gibi uygulamalar yalnız kendi yapılandırılmış
klasörlerini bağlar.

## Sonuç

- Her yoldan çalışır; öğeler kullanıcının disklerinden yalıtılır.
- Her girdi iki kez kopyalanır (CLI → hub → worker). Görüntü ve kısa klipler için sorun
  değil; büyük videolar ileride başka bir yol isteyebilir (o zaman yeni karar).
- Hub'a sonuçlar için disk ve bir saklama süresi temizleyicisi (`MSHUB_JOB_RETENTION`)
  gerekir.
