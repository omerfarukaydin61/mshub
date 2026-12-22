# 0006 — Tek GPU bir VRAM bütçesiyle paylaşılır; boştaki modeller LRU tahliye edilir, uygulamalar yalnız istekle

Tarih: 2026-12-21 · Durum: kabul edildi

## Bağlam

16 GB VRAM var. SAM 3, Hunyuan3D-2 (dokuyla) ve ComfyUI'nin her biri bunun büyük kısmını
tutabilir. İkisi birlikte belleği tüketip iş ortasında çökebilir. Docker Desktop/WSL2
altında konteyner başına gerçek VRAM ölçümü güvenilir değil (?). Bu yüzden hub'ın basit
ve öngörülebilir bir kurala ihtiyacı var.

## Karar

- GPU'lu her öğe `vram_gb` bildirir (öğe gerçeklenirken bir kez ölçülür).
- Hub çalışan öğelerin defterini tutar. Defter `MSHUB_VRAM_BUDGET_GB`'yi aşacaksa yeni
  bir öğeyi asla başlatmaz.
- Yeni öğe sığmazsa hub `ready` (boştaki) **modelleri** durdurur; en uzun süredir
  kullanılmayan önce, sığana kadar.
- `busy` öğeler asla tahliye edilmez. Uygulamalar yalnız çağrı `--evict` verirse tahliye
  edilir.
- Yine sığmazsa: tutanları listeleyen `vram_busy` hatası. `--wait` ile iş, yeterli yer
  açılana kadar kuyrukta bekler.

## Sonuç

- Öngörülebilir. Tahminler dürüst olduğu sürece iki modelin aynı anda yüklenmesinden
  OOM çıkmaz.
- Tahminler yanlış olabilir; ölçüme dayalı yaklaşım bekleyen işler havuzunda (04).
- mshub dışında GPU kullanan süreçler (oyunlar, Windows ComfyUI) görünmez; bütçe masaüstü
  için pay bırakır.
