# services/hunyuan3d

[English](README.md) · Türkçe

Tek bir nesne görüntüsünden 3B mesh (GLB ya da OBJ). Şekil Hunyuan3D-2.1 ile üretilir;
`--texture` ile Hunyuan3D-2.0'ın boyama modeli dokuyu üretip GLB'ye gömer. Sürüm seçimi:
[../../mshub-docs/tr/kararlar/0010-hunyuan3d-sekil-2-1-doku-2-0.md](../../mshub-docs/tr/kararlar/0010-hunyuan3d-sekil-2-1-doku-2-0.md).

Tür: **model öğesi**. Compose servisi değildir: hub `mshub.yaml`'a göre derler, başlatır ve
durdurur. İmaj ve konteyner adı `mshub-hunyuan3d`
([../../mshub-docs/tr/kararlar/0003-manifest-tabanli-ogeler.md](../../mshub-docs/tr/kararlar/0003-manifest-tabanli-ogeler.md)).

## Çalıştırma

```bash
hf download tencent/Hunyuan3D-2.1 --include "hunyuan3d-dit-v2-1/*"   # bir kez
hf download tencent/Hunyuan3D-2 --include "hunyuan3d-delight-v2-0/*" --include "hunyuan3d-paint-v2-0/*"
mshub info hunyuan3d
mshub run hunyuan3d --image kupa.png
mshub run hunyuan3d --image kupa.png --texture
mshub run hunyuan3d --image kupa.png --octree_resolution 384 --format obj
```

Geliştirme (host'ta yalnız sözleşme katmanı kurulur; torch ve model kodu Linux'a özel):

```bash
uv sync && uv run pytest        # taklit üreticiyle birim testleri
mshub build hunyuan3d           # imaj: hub derler
```

## Yapı

| Modül | İş |
|---|---|
| `src/mshub_hunyuan3d/app.py` | worker sözleşmesi: `/healthz`, `/api/infer`; model arka planda yüklenir |
| `src/mshub_hunyuan3d/core.py` | ayar doğrulama, EXIF yönü, arka plan kararı, soluk alfa temizliği, sonuç zip'i (torch'suz) |
| `src/mshub_hunyuan3d/model.py` | şekil: checkpoint'i HF cache'ten `from_single_file` ile yükler, rembg, ısınma; doku: boyama pipeline'ını kurar, şekil↔doku takası |

Sabitler:
- torch 2.11.0 ve torchvision 0.26.0, PyTorch'un cu130 index'inden (`pyproject.toml` + `uv.lock`);
- transformers < 5: 5.x DINOv2 katman adlarını değiştirdi, 2.1 checkpoint'i eski adlarla kayıtlı;
- `pymeshlab`'ın gömülü Qt/OpenGL kütüphaneleri için çalışma aşamasında `libgl1` ve
  yardımcıları kurulur (ekran açılmaz, yalnız içe aktarılabilmesi için);
- `hy3dshape` ve `hy3dgen` paket değil. Dockerfile onları seyrek klonla `/opt/hunyuan`'a
  koyar (`PYTHONPATH`): `hy3dshape` `Tencent-Hunyuan/Hunyuan3D-2.1` `82920d6`'dan, yalnız
  `hy3dgen.texgen` `Tencent-Hunyuan/Hunyuan3D-2` `f8db630`'dan;
- `custom_rasterizer` (CUDA eklentisi) ayrı bir aşamada `nvidia/cuda:13.0.2-devel` üzerinde
  RTX 20–50 mimarileri için wheel olarak derlenir (torch cu130'un CUDA'sıyla aynı ana sürüm) ve venv'e
  kurulur; derleyici çalışma imajına girmez. `differentiable_renderer`'ın C++ modülü derlenmez:
  upstream de yanındaki saf Python `mesh_processor.py`'yi kullanır;
- rembg'nin `u2net.onnx`'i derlemede indirilir ve md5'i doğrulanır (`U2NET_HOME=/opt/rembg`);
  konteyner çalışırken internete çıkmaz.

Upstream'in `from_pretrained`'i modeli `~/.cache/hy3dgen`'e kopyalamaya çalışır. Worker onun
yerine dosyaları `hf_hub_download` ile salt-okur cache'ten bulur ve `from_single_file` ile
yükler. DiT checkpoint'i model, VAE ve görüntü kodlayıcısını birlikte taşır; ayrı VAE klasörü
gerekmez.

Upstream'den ayrılıklar, hepsi canlı denemeyle:
- Yüzey çıkarımı `num_chunks=20000` ile koşar. Gradio'nun 200000'i tepe VRAM'i 13,7 GB'a
  çıkarıyor; 20000 aynı süre ve aynı mesh ile 8,7 GB.
- rembg'nin yumuşak maskesi arka planda neredeyse görünmez alfa (≤ 8/255) bırakır; hy3dshape
  bunu nesne sayıp altına zemin plakası üretiyordu. Silmeden sonra o pikseller tam saydam olur.
- Boyama pipeline'ı `from_pretrained(custom_pipeline=…)` yerine sabitli sınıflardan bileşen
  bileşen kurulur: diffusers 0.43 ağırlık klasöründeki `unet/modules.py`'yi
  `trust_remote_code` olmadan çalıştırmıyor; böylece HF cache'ten kod çalışmaz.
- Şekil ve doku modelleri birlikte 16 GB'a sığmaz; 2.0'ın `--low_vram_mode`'u (CPU
  boşaltması) bu kodla çalışmıyor. Onun yerine takas: doku modelleri ilk doku isteğinde RAM'e
  yüklenir; istekte şekil modeli RAM'e, doku modelleri GPU'ya geçer, boyamadan sonra tersi.
  `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` parçalanmayı azaltır.
- Yüklemeden ve takastan sonra `malloc_trim`: süreç boşalan belleği tutuyordu (RSS
  12,8 → 8,6 GB); Docker VM'inin RAM'i sınırlı, tutulan bellek ağırlık dosyalarının sayfa
  önbelleğini ve takas alanını yiyordu.
- Dokudan önce mesh 40 bin üçgene indirilir (upstream'in `FaceReducer` varsayılanı).

## Ölçüm (RTX 5070 Ti, octree 256, 50 adım)

| | |
|---|---|
| ilk açılış (ağırlık okuma + ısınma) | 100–123 sn; dosyalar sayfa önbelleğinde değilse daha uzun |
| sıcak istek, dokusuz | ~35 sn (şekil ~34 sn, arka plan silme ≤ 0,4 sn) |
| sıcak istek, dokulu | ~75 sn: şekil 34, üçgen azaltma 2,5–3, takas 8–11 + 6, boyama 21–24 sn |
| ilk doku isteği | +40 sn (doku modelleri RAM'e) |
| VRAM | yüklü ~7,4 GB; tepe şekilde ~8,7 GB, dokuda ~11,2 GB |
| RAM (konteyner) | dokudan sonra ~10 GB sürekli; doku modelleri ilk yüklenirken anlık ~20 GB |
| çıktı | dokusuz: 300–320 bin üçgen, GLB ~5,5 MB; dokulu: 40 bin üçgen, 2048² doku, GLB ~2,9 MB |

Docker VM'inin RAM'i 24 GB (`.wslconfig`). Doku kullanılmışken hunyuan3d ~10 GB tutar; başka
büyük öğeler (comfyui) aynı anda açıksa takas alanına düşülür ve yükleme ile takas yavaşlar.

Arka plan silme u2net'in sınırını taşır: beyaz zeminde beyaz bir parça (ör. tabela) nesneden
ayrılamayabilir. Böyle görüntülerde arka planı önceden silinmiş (saydam) PNG vermek en iyisi;
saydam görüntüde silme zaten atlanır.

## Ortam değişkenleri

Hub, konteyneri oluştururken manifestten verir.

| Değişken | Örnek | Açıklama |
|---|---|---|
| `MSHUB_WORKER_PORT` | `8000` | dinleme portu |
| `HF_HUB_CACHE` | `/hf/hub` | salt-okur bağlı HF hub cache |
| `HF_HUB_OFFLINE` | `1` | ağırlık indirme kapalı |
| `MSHUB_HUNYUAN3D_SHAPE_REPO` | `tencent/Hunyuan3D-2.1` | şekil modelinin HF reposu |
| `MSHUB_HUNYUAN3D_SHAPE_SUBFOLDER` | `hunyuan3d-dit-v2-1` | repodaki model klasörü |
| `MSHUB_HUNYUAN3D_TEXTURE_REPO` | `tencent/Hunyuan3D-2` | doku modellerinin HF reposu (`hunyuan3d-delight-v2-0/`, `hunyuan3d-paint-v2-0/`) |

## Uçlar

- `GET /healthz` — model yüklenip ısınınca 200, öncesinde 503. Yükleme başarısız olursa
  süreç çıkar; sebep loglarda kalır.
- `POST /api/infer` — multipart `params` + `image` → zip
  ([03-sozlesmeler.md §2](../../mshub-docs/tr/03-sozlesmeler.md#2-worker-sözleşmesi-hub--model-öğesi)).
