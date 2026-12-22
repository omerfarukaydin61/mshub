# services/sam3

[English](README.md) · Türkçe

SAM 3.1: bir kavramın görüntüdeki her örneğini metin ya da örnek kutu istemiyle ayırır;
maskeler, bindirme ve JSON döner. Ağırlık ve istem seçimi:
[../../mshub-docs/tr/kararlar/0009-sam3-1-goruntu-yolu.md](../../mshub-docs/tr/kararlar/0009-sam3-1-goruntu-yolu.md).

Tür: **model öğesi**. Compose servisi değildir: hub `mshub.yaml`'a göre derler, başlatır ve
durdurur. İmaj ve konteyner adı `mshub-sam3`
([../../mshub-docs/tr/kararlar/0003-manifest-tabanli-ogeler.md](../../mshub-docs/tr/kararlar/0003-manifest-tabanli-ogeler.md)).

## Çalıştırma

```bash
hf download facebook/sam3.1 --include "sam3.1_multiplex.pt"   # bir kez, lisans kabulünden sonra
mshub info sam3
mshub run sam3 --image foto.jpg --prompt "car"
mshub run sam3 --image raf.jpg --box 120,80,260,300            # kutudakine benzeyen her şey
```

Geliştirme (host'ta yalnız sözleşme katmanı kurulur; torch ve sam3 Linux'a özel bağımlılıklar):

```bash
uv sync && uv run pytest        # taklit segmentleyiciyle birim testleri
mshub build sam3                # imaj: hub derler (torch 2.10.0+cu128, ~ dk'lar)
```

## Yapı

| Modül | İş |
|---|---|
| `src/mshub_sam3/app.py` | worker sözleşmesi: `/healthz`, `/api/infer`; model arka planda yüklenir |
| `src/mshub_sam3/core.py` | istem doğrulama, EXIF yönü, maske PNG'leri, bindirme, sonuç zip'i (torch'suz) |
| `src/mshub_sam3/model.py` | checkpoint'i HF cache'ten bulur, anahtar uyumunu denetler, `Sam3Processor`, bf16 |

Sürümler `pyproject.toml` + `uv.lock`'ta sabit:
- torch 2.10.0 ve torchvision 0.25.0, PyTorch'un cu128 index'inden;
- `sam3`, `facebookresearch/sam3` commit `8a0d491`;
- setuptools < 82, çünkü `sam3` `pkg_resources` kullanıyor.

Ortak `pytorch:2.16.0-cuda13.2` tabanı kullanılmaz: `sam3`, torch 2.16'da kaldırılan
`torch.jit.script`'i kullanır.

## Ortam değişkenleri

Hub, konteyneri oluştururken manifestten verir.

| Değişken | Örnek | Açıklama |
|---|---|---|
| `MSHUB_WORKER_PORT` | `8000` | dinleme portu |
| `HF_HUB_CACHE` | `/hf/hub` | salt-okur bağlı HF hub cache |
| `HF_HUB_OFFLINE` | `1` | ağırlık indirme kapalı |
| `MSHUB_SAM3_REPO` | `facebook/sam3.1` | checkpoint'in HF reposu |
| `MSHUB_SAM3_CHECKPOINT` | `sam3.1_multiplex.pt` | repodaki checkpoint dosyası |

## Uçlar

- `GET /healthz` — model yüklenince 200, öncesinde 503. Yükleme başarısız olursa süreç
  çıkar; sebep loglarda kalır.
- `POST /api/infer` — multipart `params` + `image` → zip
  ([03-sozlesmeler.md §2](../../mshub-docs/tr/03-sozlesmeler.md#2-worker-sözleşmesi-hub--model-öğesi)).
  - `400`: istem yok; kutu 4'ün katı değil, ters ya da görüntü dışında; eşik 0–1 dışında;
    görüntü okunamıyor.
  - `500`: model hatası (ör. VRAM yetmedi); worker ayakta kalır.
