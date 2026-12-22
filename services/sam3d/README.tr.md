# services/sam3d

[English](README.md) · Türkçe

Görüntüdeki maskeli bir nesnenin 3B'si: köşe renkli mesh (GLB), gaussian splat (PLY) ve
nesnenin kameraya göre yeri. Meta'nın SAM 3D Objects modeli; kurulum ve VRAM seçimleri:
[../../mshub-docs/tr/kararlar/0012-sam3d-objects.md](../../mshub-docs/tr/kararlar/0012-sam3d-objects.md).

Tür: **model öğesi**. Compose servisi değildir: hub `mshub.yaml`'a göre derler, başlatır ve
durdurur. İmaj ve konteyner adı `mshub-sam3d`
([../../mshub-docs/tr/kararlar/0003-manifest-tabanli-ogeler.md](../../mshub-docs/tr/kararlar/0003-manifest-tabanli-ogeler.md)).

## Çalıştırma

```bash
# bir kez: facebook/sam-3d-objects erişimi kısıtlı, önce Hugging Face'te erişim isteyin
hf download facebook/sam-3d-objects --include "checkpoints/*"
hf download Ruicheng/moge-vitl
mshub info sam3d
mshub run sam3 --image oda.jpg --prompt "chair" --out sandalye   # maske
mshub run sam3d --image oda.jpg --mask sandalye/masks/0.png
mshub run sam3d --image kupa.png                                 # saydam arka planlı görüntü
```

Geliştirme (host'ta yalnız sözleşme katmanı kurulur; torch ve model kodu Linux'a özel):

```bash
uv sync && uv run pytest        # taklit modelle birim testleri
mshub build sam3d               # imaj: hub derler
```

## Yapı

| Modül | İş |
|---|---|
| `src/mshub_sam3d/app.py` | worker sözleşmesi: `/healthz`, `/api/infer`; model arka planda yüklenir |
| `src/mshub_sam3d/core.py` | ayar doğrulama, EXIF yönü, maskeyi alfa kanalına yazma, sonuç zip'i (torch'suz) |
| `src/mshub_sam3d/model.py` | `pipeline.yaml`'dan kurulum (hedef beyaz listesi), modelleri CPU'da tutup sırayla GPU'ya alma, GLB/PLY dışa aktarımı |

Sabitler:
- torch 2.8.0 ve torchvision 0.23.0, PyTorch'un cu128 index'inden; kaolin 0.18.0 NVIDIA'nın
  `torch-2.8.0_cu128` wheel sayfasından (`pyproject.toml` + `uv.lock`). Upstream torch
  2.5.1 cu121'e sabitli; o sürümde `sm_120` yok;
- `spconv-cu126` 2.3.8 (seyrek evrişim) torch'un CUDA 12.8 çalışma zamanıyla çalışır;
- MoGe upstream'in sabitlediği `a8c3734` commit'inden;
- `sam3d_objects` paket olarak kurulmaz: Dockerfile `facebookresearch/sam-3d-objects`
  `f91db41`'den yalnız kaynak dizinini `/opt/sam3d`'ye koyar (`PYTHONPATH`);
- pytorch3d (`75ebeea`) ve gsplat (`2323de5`) ayrı bir aşamada `nvidia/cuda:12.8.1-devel`
  üzerinde RTX 20–50 mimarileri için wheel olarak derlenir; derleyici çalışma imajına girmez;
- dinov2'nin kodu (`7764ea0`) imajda torch.hub önbelleğinde (`TORCH_HOME=/opt/torch`):
  koşul kodlayıcısı onu `torch.hub.load` ile yükler, konteyner GitHub'a çıkmaz;
- dikkat katmanları torch'un `sdpa`'sıyla çalışır (upstream'in varsayılanı): flash-attn ve
  xformers gerekmez;
- open3d ve pyvista içe aktarılırken yüklenen kütüphaneler için çalışma aşamasında `libegl1`,
  `libusb-1.0-0` ve yardımcıları kurulur (ekran açılmaz).

Upstream'den ayrılıklar:
- Upstream bütün modelleri (~13 GB, fp32) GPU'da kurar; resmi gereksinim 32 GB VRAM.
  Worker modelleri CPU'da kurar, her model çağrılmadan hemen önce GPU'ya alır, o an GPU'da
  olanı CPU'ya indirir; iş bitince GPU'da yalnız MoGe kalır.
- `notebook/inference.py` kullanılmaz (gradio, kaolin görselleştirici, `CONDA_PREFIX`
  ister); aynı çağrı (`with_mesh_postprocess=False`, `use_vertex_color=True`) burada.
- Hydra hedefleri upstream'in beyaz listesiyle denetlenir (`sam3d_objects`, `torch`,
  `torchvision`, `moge`).
