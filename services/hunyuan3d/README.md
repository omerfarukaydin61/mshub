# services/hunyuan3d

Hunyuan3D-2: tek görüntüden 3B mesh (GLB); doku üretimi ayrı adım.

Tür: **model öğesi** — compose servisi değildir; hub `mshub.yaml`'a göre derler, başlatır ve
durdurur (imaj ve konteyner adı `mshub-hunyuan3d`; [../../mshub-docs/kararlar/0003-manifest-tabanli-ogeler.md](../../mshub-docs/kararlar/0003-manifest-tabanli-ogeler.md)).
Gerçekleme: Faz 6 ([../../mshub-docs/04-yol-haritasi.md](../../mshub-docs/04-yol-haritasi.md)).

## Çalıştırma

```bash
mshub info hunyuan3d
mshub run hunyuan3d --image nesne.png
docker build -t mshub-hunyuan3d:dev .     # yalnız hub dışı deneme; iş sonunda imaj silinir
```

## Ortam değişkenleri

Hub, konteyneri oluştururken manifestten verir.

| Değişken | Örnek | Açıklama |
|---|---|---|
| `MSHUB_WORKER_PORT` | `8000` | dinleme portu |
| `HF_HUB_CACHE` | `/hf/hub` | salt-okur bağlı HF hub cache |
| `HF_HUB_OFFLINE` | `1` | ağırlık indirme kapalı |

## Uçlar

- `GET /healthz` — model yüklenince 200, öncesinde 503.
- `POST /api/infer` — multipart `params` + dosyalar → zip ([03-sozlesmeler.md §2](../../mshub-docs/03-sozlesmeler.md#2-worker-sözleşmesi-hub--model-öğesi)).
