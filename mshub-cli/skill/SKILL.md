---
name: mshub
description: Bu PC'deki yerel ML modellerini Docker'da çalıştıran `mshub` CLI'ı. Bir dosya üzerinde model işi istendiğinde kullan (görüntü segmentasyonu / maske, görüntüden 3B mesh, ComfyUI iş akışı ve katalogdaki diğerleri) ya da kullanıcı mshub'dan, hub'dan, "yerel model"den söz ettiğinde.
---

# mshub

`mshub` her klasörden çalışır. Hub `MSHUB_URL`'de (kullanıcı env'i, tanımlı) modeli istek
gelince açar, GPU'ya yükler, işi yapar, sonucu bulunulan klasöre yazar. Katalog büyür:
hangi modelin olduğunu ve bayraklarını her zaman CLI'dan öğren.

## Akış

1. **`mshub`** → durum tablosu. Durum sütunundaki etiket, düz bir çağrının şu an ne
   yapacağıdır (terminalde renkli; boruda yalnız etiket görünür, kararı etikete göre ver):
   - **hazır**: açık, iş hemen işlenir.
   - **açılabilir**: soğuk başlar; büyük modellerde ilk iş dakikalar sürer. Gerekçe
     ("boştaki sam3 durur") başka bir modelin kapanacağını söyler; bu normaldir.
   - **açılamaz**: gerekçeyi kullanıcıya aktar ve orada dur. Ağırlık indirmek ve `--evict`
     ile kullanıcının açık uygulamasını kapatmak kullanıcının kararıdır.
2. **Model seç:** `mshub docs` bütün kataloğu (açıklamalar, etiketler, parametreler)
   tek markdown'da verir; `mshub info <ad>` tek öğeyi. İşe uyan modeli açıklama ve
   etiketlerden seç; parametre dilini (ör. İngilizce istem) yardım söyler.
3. **`mshub run <ad> --<param> DEĞER … --out <dizin> --json`**
   - Dosya parametresine yol verilir; CLI yükler. `--out` yoksa açılır.
   - Soğuk başlangıçta komuta zaman aşımı koyma; uzun sürecekse arka planda çalıştır.
   - stderr'e her durum değişiminde bir satır gelir (`sam3: starting — …`); stdout'a
     `--json` sonucu: `{"job": …, "out": <klasör>, "files": [<dosyalar>]}`. Yollar mutlak
     ve `/` ayraçlıdır, her dizinden okunur.
   - Sonuç eski dosyaların üzerine yazılmaz: çakışırsa `<out>/<ad>-<kısa-kimlik>/` altına
     açılır. Dosyaları `files`'tan oku.
4. **Çıkış kodu** sonucu söyler:

   | Kod | Anlamı | Ne yap |
   |---|---|---|
   | 0 | tamam | `files`'ı kullan |
   | 2 | bayrak / parametre hatası | `mshub run <ad> --help`'e bak, düzelt |
   | 3 | hub'a ulaşılamıyor | kullanıcıya söyle (hub `mshub-platform`'da `make up` ile açılır) |
   | 4 | kabul: ağırlık, VRAM ya da bağlama yok | hatanın ipucunu kullanıcıya aktar |
   | 5 | iş başarısız | mesajı oku; gerekirse `mshub logs <ad>` |

## Kullanıcıya bırakılanlar

`mshub build`, `mshub stop`, `--evict` ve `comfyui`'yi açıp kapatmak kullanıcının açık
işlerini etkiler: bunları yalnız kullanıcı isteyince çalıştır. Hub, mshub dışında GPU
kullanan programları (oyunlar, Windows'taki uygulamalar) görmez; yeşil ya da turuncu bir
öğe bu yüzden yine de yavaş çalışabilir.
