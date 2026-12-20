# services/sam3

SAM 3: bir kavramın görüntüdeki her örneğini metin, kutu ya da nokta istemiyle ayırır; maskeler, bindirme ve JSON döner.

Tür: **model öğesi** — compose servisi değildir; hub `mshub.yaml`'a göre derler, başlatır ve
durdurur (imaj ve konteyner adı `mshub-sam3`; [../../mshub-docs/kararlar/0003-manifest-tabanli-ogeler.md](../../mshub-docs/kararlar/0003-manifest-tabanli-ogeler.md)).
Gerçekleme: Faz 4 ([../../mshub-docs/04-yol-haritasi.md](../../mshub-docs/04-yol-haritasi.md)).

## Çalıştırma

```bash
mshub info sam3
mshub run sam3 --image foto.jpg --prompt "car"
docker build -t mshub-sam3:dev .     # yalnız hub dışı deneme; iş sonunda imaj silinir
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
