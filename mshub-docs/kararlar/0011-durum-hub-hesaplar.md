# 0011 — Bir öğenin şu an çalışıp çalışamayacağını hub hesaplar; CLI renkle gösterir

Tarih: 2026-12-22 · Durum: kabul edildi

## Bağlam

Kullanıcı `mshub` yazınca her modelin durumunu renkle görmek istedi: GPU'da hazırsa yeşil,
GPU'ya alınabilecekse turuncu, alınamıyorsa (ör. ağırlık inmemiş) kırmızı.

Katalog yanıtında `state`, `weights` ve `vram_gb` var; `ps` VRAM defterini verir. Ama
"alınabilir mi" sorusunun cevabı hakemin tahliye kuralına bağlı (0006): boştaki modeller
kendiliğinden tahliye edilir, boştaki uygulamalar yalnız `--evict` ile, `busy` öğeler hiç.
CLI bunu kendisi hesaplasaydı kural iki yerde yaşardı.

## Karar

Kullanıcı istedi ve onayladı (2026-12-22).

- Hub katalog yanıtına her öğe için `availability: {status, reason}` ekler. `status`, düz bir
  `mshub run` / `mshub start` çağrısının şu an ne yapacağıdır:

  | `status` | Renk | Anlamı | Örnek gerekçe |
  |---|---|---|---|
  | `ready` | yeşil | konteyner açık, istek hemen işlenir | `iş yapıyor; yeni iş sıraya girer` |
  | `startable` | turuncu | kapalı ama şimdi açılabilir (soğuk başlangıç) | `boştaki sam3 durur`, `ilk çalıştırmada derlenir` |
  | `blocked` | kırmızı | düz çağrı kabul hatasıyla döner | `ağırlık yok`, `VRAM yok; --evict comfyui'yi durdurur` |

- VRAM kararı hakemin tahliye planından gelir (`--evict` olmadan), yan etkisiz. `--evict`
  ile sığacaksa öğe yine `blocked`'tır, gerekçe bunu söyler: bayrak kullanıcının açık
  uygulamasını kapatır.
- CLI yalnız çizer: `ls` tablosunda nokta + gerekçe; çıplak `mshub` aynı tabloyu VRAM
  satırı ve komut ipucuyla gösterir (yardım `mshub --help`'te).

## Sonuç

- Renk ile gerçek davranış aynı kaynaktan gelir; tahliye kuralı değişirse renkler de değişir.
- Defter manifest tahminleriyle tutulur (0006): mshub dışında GPU kullanan bir süreç (oyun,
  Windows'taki ComfyUI) görünmez, öğe yine yeşil ya da turuncu görünebilir.
- Katalog yanıtı biraz büyür; ağırlık ve imaj denetimi zaten her sorguda yapılıyordu.
