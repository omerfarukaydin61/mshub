# Durum

Son güncelleme: 2026-12-22

## Aktif faz

**Faz 8: sam3d öğesi (SAM 3D Objects)** 🟨 (2026-12-22, kullanıcı isteği). Ağırlıklar kapılı;
imaj ve worker hazır (taklit modelle 21 test); gerçek deneme ağırlıkları bekliyor. Bekleyen işler 04'ün sonundaki havuzda; oradan bir iş bir faza
taşınmadan başlanmaz.

## Son yapılan

- **Faz 9 bitti (2026-12-22):** repo İngilizce; README'ler ve belgeler Türkçe de var
  (`README.tr.md`, `mshub-docs/tr/`, karar 0013). Ayrıntı:
  [04-yol-haritasi.md](04-yol-haritasi.md), Faz 9 Sonuç.
- **Git remote açıldı (2026-12-22):** GitHub'da, `main` gönderildi; repo herkese açık (kullanıcı
  kararı). Repo SHA-256
  nesne biçiminde (remote öyle açıldı); geçmiş çevrildi, içerik ve tarihler aynı.
- **Repo başka PC'lere hazırlandı (2026-12-22):** kişisel yollar belgelerden çıktı, CUDA
  eklentileri RTX 20–50 için derleniyor, `.gitattributes` eklendi, ComfyUI yolları isteğe
  bağlı oldu (boşsa yalnız `comfyui` açılamaz); `sam3d` öğesinin kodu repoda, canlı denemesi
  ağırlıkları bekliyor (Faz 8).
- **Faz 7 bitti, commit `v0.0.8` (2026-12-22)** — ayrıntı:
  [04-yol-haritasi.md](04-yol-haritasi.md#faz-7--durum-göstergesi--agent-skilli) Sonuç.
  - Hub katalog yanıtında `availability` (karar 0011); çıplak `mshub` ve `ls` her öğeyi
    yeşil `ready` / turuncu `startable` / kırmızı `blocked` ve gerekçesiyle gösterir.
  - `mshub-cli/skill/SKILL.md` + `make install-skill`; yalnız skill'i okuyan bir agent
    model adı verilmeden sam3'le maske çıkardı.
  - `--json` yolları mutlak; terminal yokken ilerleme satır satır.
- **Faz 6 bitti, commit `v0.0.7` (2026-12-22)** — ayrıntı:
  [04-yol-haritasi.md](04-yol-haritasi.md#faz-6--hunyuan3d-öğesi) Sonuç.
  - `services/hunyuan3d`: şekil Hunyuan3D-2.1, `--texture` ile doku 2.0 (karar 0010);
    torch 2.11.0+cu130, `custom_rasterizer` `sm_120` için ayrı aşamada derleniyor.
  - Canlı: sıcak dokusuz ~35 sn (VRAM ~8,7 GB), sıcak dokulu ~75 sn (VRAM ~11,2 GB);
    şekil ve doku modelleri GPU'da yer değiştiriyor.
  - Hub: `hf download` ipucu birden çok desende `--include`'u tekrarlıyor.
- **Faz 5 bitti, commit `v0.0.6` (2026-12-21)** — ayrıntı:
  [04-yol-haritasi.md](04-yol-haritasi.md#faz-5--comfyui-öğesi) Sonuç.
  - `services/comfyui`: host'taki ComfyUI klasörü (rw), modeller (ro) ve iş akışları
    (ro, kullanıcı istedi) bağlı; imaj torch 2.11.0+cu130, Python bağımlılıkları
    `mshub-comfyui-venv` volume'unda, yalnız requirements değişince kurulur.
  - cu128'den cu130'a geçildi: onnxruntime-gpu CUDA 13 istiyor (DWPose CPU'ya düşüyordu),
    ComfyUI CUDA < 13 için yavaşlık uyarısı veriyordu.
  - Canlı: ilk açılış 172–176 sn, sonraki 17–23 sn; iş akışının bütün node tipleri yüklü;
    Windows klasöründe ComfyUI'nin kendi yazdıkları dışında değişiklik yok.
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

## Sıradaki adım

1. **Kullanıcı:** `facebook/sam-3d-objects` erişimi + `hf download facebook/sam-3d-objects
   --include "checkpoints/*"` ve `hf download Ruicheng/moge-vitl`.
2. Faz 8: ağırlıklar inince `pipeline.yaml`'a göre model katmanı (GPU'ya sırayla alma)
   denenir, tepe VRAM ölçülür, manifestteki `vram_gb` düzeltilir.

## Ertelenen

- CI işi (04, havuz).

## Dikkat

- Git reposu SHA-256 biçiminde: SHA-1 bir remote'a push edilemez; bunu desteklemeyen eski
  git sürümleri ve araçlar repoyu açamaz.
- Skill'in kaynağı `mshub-cli/skill/SKILL.md`; değişince `make install-skill`. Yeni bir yetenek
  türü (video, ses…) eklenince skill açıklamasındaki örneklere de eklenir (06).

- `hunyuan3d` iki upstream commit'ine (2.1 `82920d6`, 2.0 `f8db630`) ve `transformers<5`'e
  bağlı (karar 0010, 06). Biri değişirse şekil ve doku birlikte canlı denenir; torch
  değişirse `custom_rasterizer` aşamasının CUDA devel imajı da aynı ana sürüme çekilir.
- Doku kullanılmışken `hunyuan3d` ~10 GB RAM tutar; denenen Docker VM'i 24 GB. comfyui ile aynı anda
  açıkken takas alanına düşülebilir (açılış ve takas yavaşlar).
- Hub Docker soketini bağlar: asla `127.0.0.1` dışına bağlanmasın.
- HF home asla bağlanmaz (içinde `token` dosyası var); yalnız `hub/` klasörü.
- ComfyUI klasörü kullanıcının canlı kurulumu. mshub orada, ComfyUI'nin kendi yazdıkları
  (çıktılar, Manager'ın kurduğu node'lar) dışında hiçbir dosyayı değiştirmemeli.
- GPU tabanı CUDA ≤ 13.3 olmalı (sürücü tavanı); 13.4/13.5 imajları çalışmaz.
- Docker Desktop güncellenirse `mshub-hub/Dockerfile`'daki `docker:<sürüm>-cli` etiketi de
  motor sürümüne çekilir (06-ortam).
- Çalışan öğeye sonradan verilen `--keep` yalnız bellekte durur; hub yeniden başlarsa
  konteynerin oluşturma anındaki boşta süresi geri gelir.
- `comfyui` imajı torch 2.11.0+cu130 (karar 0008); ComfyUI ya da bir node torch
  sürümü isterse `requirements-image.txt` değişir, kısıt dosyası imajla birlikte yenilenir.
- Docker Desktop'ın derleme cache'i sınırı 150 GB olmalı (06). Docker Desktop sıfırlanır ya
  da güncellemede ayar kaybolursa büyük öğelerin pip katmanları cache'ten düşer (4–8 dk).
- `sam3` imajı ortak torch tabanını kullanmaz (karar 0009). `sam3` commit'i değişirse
  3.1 checkpoint'inin anahtar uyumu yeniden denetlenir (worker uymazsa açılışta çıkar).
- Hub `/src`'yi salt-okur görür; `.env` de oradadır. `.env`'e sır girerse hub'ın onu
  okumadığından emin olunmalı.

## Açık sorular

- Yok.
