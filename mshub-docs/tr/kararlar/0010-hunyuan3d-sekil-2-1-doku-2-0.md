# 0010 — hunyuan3d öğesi şekli Hunyuan3D-2.1, dokuyu Hunyuan3D-2.0 ile üretir

Tarih: 2026-12-21 · Durum: kabul edildi

## Bağlam

Plan Hunyuan3D-2'yi varsayıyordu. Kullanıcı önce `tencent/Hunyuan3D-2.1`'i indirdi (30 dosya,
14,9 GB), sonra `tencent/Hunyuan3D-2`'yi indirmeye başladı. Kart RTX 5070 Ti, 16 GB.

Resmi belgelere göre (Context7, 2026-12-21):

| | Şekil (görüntü → dokusuz mesh) | Doku | Kurulum |
|---|---|---|---|
| **2.1** (`Tencent-Hunyuan/Hunyuan3D-2.1`, `82920d6`) | 10 GB VRAM | 21 GB VRAM; ikisi birlikte 29 GB | Python 3.10 + torch 2.5.1 cu124'te denenmiş. `requirements.txt` eski sürümlere sabitli; doku tarafı `bpy==4.0` (yalnız Python 3.10 tekerleği), `cupy-cuda12x`, `deepspeed` ve elle indirilen RealESRGAN ağırlığı ister |
| **2.0** (`Tencent-Hunyuan/Hunyuan3D-2`, `f8db630`) | 6 GB; `turbo`/`fast` alt modelleri | "şekil + doku toplam 16 GB", `--low_vram_mode` (CPU'ya boşaltma) ile | `hy3dgen` pip paketi, sabitleme yok |

İki sürümün doku adımı da `sm_120` için derlenmesi gereken CUDA eklentileri ister
(`custom_rasterizer`, `differentiable_renderer`). torch 2.5.1 cu124 `sm_120`'yi desteklemez.

2.0'ın doku adımı bir mesh ve bir görüntü alır; mesh'i hangi şekil modelinin ürettiğine
bakmaz.

## Karar

Kullanıcı onayladı (2026-12-21).

- **Şekil: Hunyuan3D-2.1.**
  - Ağırlık: `tencent/Hunyuan3D-2.1` → `hunyuan3d-dit-v2-1/` (VAE bu checkpoint'in içinde).
  - Kod: `hy3dshape` (`Hunyuan3D-2.1`, commit'e sabitli). Görüntü kodlayıcısı (DINOv2) şekil
    checkpoint'inin içinde; ayrı indirme yok.
- **Doku: Hunyuan3D-2.0.**
  - Ağırlık: `tencent/Hunyuan3D-2` → `hunyuan3d-delight-v2-0/`, `hunyuan3d-paint-v2-0/`.
  - Kod: `hy3dgen.texgen` (`Hunyuan3D-2`, commit'e sabitli). Yalnız `custom_rasterizer`
    derlenir; `differentiable_renderer`'ın C++ modülünü upstream de kullanmaz (göreli içe
    aktarma yanındaki saf Python `mesh_processor.py`'yi bulur).
  - Boyama pipeline'ı `from_pretrained(custom_pipeline=…)` ile değil, imajdaki sabitli
    sınıflardan bileşen bileşen kurulur: diffusers 0.43 ağırlık klasöründeki `unet/modules.py`'yi
    `trust_remote_code` olmadan çalıştırmıyor; böylece HF cache'ten hiç kod çalışmaz.
- Tek imaj, tek worker. Doku isteğe bağlı bir parametredir; şekil ve doku sırayla çalışır,
  aynı anda VRAM'de durmaz.
- Arka plan silme (`rembg`) modeli derlemede imaja konur: konteyner çalışırken internete
  çıkmaz (`HF_HUB_OFFLINE=1` ile aynı ilke).
- torch: `sm_120`'yi destekleyen ve iki kod tabanını da çalıştıran sürüm Faz 6'da denenip
  06'ya yazılır. Aday comfyui'deki 2.11.0+cu130 (2.16'da `torch.jit.script` yok).

Seçilmeyenler:

- 2.1 dokusu: 21 GB resmi gereksinim karta sığmaz; `bpy==4.0` Python'u 3.10'a bağlar.
- 2.0 şekli: 2.1'in şekli karta sığıyor ve daha yeni; 2.0 şekli yalnız hız gerekirse
  (turbo) bekleyen işler havuzunda düşünülür.

## Sonuç

- Manifestte iki ağırlık girdisi olur. Kullanıcının 2.0'dan yalnız iki alt klasöre
  ihtiyacı var (~13,5 GB): `hf download tencent/Hunyuan3D-2 --include "hunyuan3d-paint-v2-0/*" --include "hunyuan3d-delight-v2-0/*"`.
- İki ayrı upstream kod tabanı tek imajda yaşar; ikisi de commit'e sabitlenir, güncellemede
  ikisi birlikte denenir.
- Doku adımı takasla 16 GB'a sığar (Faz 6 ölçümü): doku modelleri ilk doku isteğinde RAM'e
  yüklenir; istekte şekil modeli RAM'e, doku modelleri GPU'ya geçer, boyamadan sonra tersi.
  2.0'ın `--low_vram_mode`'u (diffusers CPU boşaltması) bu kodda çalışmıyor: pipeline tensörleri
  doğrudan `cuda`'da açıyor, yükleme de önce GPU'ya yapılıyor. Takasın bedeli istek başına
  ~30 sn aktarım.
- Lisans: 2.1'in model kartı `tencent-hunyuan-community` lisansını ve AB'de kullanım yasağını
  (`extra_gated_eu_disallowed`) belirtir; 2.0'ın koşulları kendi `LICENSE`'ında. Uyum kullanıcının
  sorumluluğunda; mshub ağırlıkları yalnız kullanıcının cache'inden okur.
