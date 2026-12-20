# 0003 — Her model/uygulama `mshub.yaml` manifestli bir bileşendir; onu compose değil hub derler ve çalıştırır

Tarih: 2026-12-21 · Durum: kabul edildi

## Bağlam

Katalog her öğenin yardımını konteyner başlatmadan, anında göstermeli; henüz derlenmemiş
öğeler de buna dahil. Model eklemek hub ya da CLI kodunu değiştirmeyi gerektirmemeli.
Desenin varsayılanı "her bileşen bir compose servisidir". Ama compose servisleri `up`'ta
başlatır ve ayakta tutar; öğelerin ise istek gelince başlaması, boşta durması ve tahliye
edilmesi gerekir.

Bir öğenin tarifinin nerede duracağı için seçenekler:
- compose servis tanımı + etiketler → iki tarif (compose + yardım) olur, compose da istek
  gelince başlatma yapmaz;
- imaja gömülü üst veri → ilk derlemeden önce görünmez;
- **öğenin dizininde bir manifest dosyası**, hub onu reponun salt-okur bağlamasından
  okur → derlemeden önce görünür, tek tarif.

## Karar

- Her öğe bir bileşendir: `services/<ad>/`. İçinde bir Dockerfile, kendi kodu ve bir
  `mshub.yaml` manifesti bulunur ([03-sozlesmeler.md §1](../03-sozlesmeler.md#1-manifest-mshubyaml)).
- Hub repoyu `/src`'ye salt-okur bağlar ve `services/*/mshub.yaml`'ları bulur. İmajları
  kendisi derler; derleme bağlamı öğe dizinidir.
- Öğeleri hub Docker API'siyle oluşturur; öğeler compose servisi değildir. Compose yalnız
  hub'ı çalıştırır ve `mshub` ağını oluşturur.

## Sonuç

- Model eklemek = yeni dizin + Dockerfile + worker + manifest; hub/CLI değişmez.
- Hub başka bileşenlerin dosyalarını okur, ama yalnız belgelenmiş manifesti ve derleme
  bağlamını; kodlarını asla. Bu, compose'un kendi `build.context`'i gibi bir dosya
  sözleşmesidir.
- `check_component` her bileşenin bir compose servisi olmasını bekler. Öğeler için çıkan
  bu uyarı beklenir; cevabı bu karardır.
