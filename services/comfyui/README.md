# services/comfyui

ComfyUI çalışma ortamı: masaüstündeki mevcut ComfyUI klasörünü bağlayıp web arayüzünü 127.0.0.1:8188'de açar ([../../mshub-docs/kararlar/0008-comfyui-mevcut-klasor.md](../../mshub-docs/kararlar/0008-comfyui-mevcut-klasor.md)).

Tür: **uygulama öğesi** — compose servisi değildir; hub `mshub.yaml`'a göre derler, başlatır ve
durdurur (imaj ve konteyner adı `mshub-comfyui`; [../../mshub-docs/kararlar/0003-manifest-tabanli-ogeler.md](../../mshub-docs/kararlar/0003-manifest-tabanli-ogeler.md)).
Gerçekleme: Faz 5 ([../../mshub-docs/04-yol-haritasi.md](../../mshub-docs/04-yol-haritasi.md)).

## Çalıştırma

```bash
mshub info comfyui
mshub open comfyui
docker build -t mshub-comfyui:dev .     # yalnız hub dışı deneme; iş sonunda imaj silinir
```

## Ortam değişkenleri

Hub, konteyneri oluştururken manifestten verir.

| Değişken | Örnek | Açıklama |
|---|---|---|
| `MSHUB_WORKER_PORT` | `8188` | arayüz portu |

## Uçlar

- `GET /` — ComfyUI arayüzü; hub sağlık yoklaması da buraya.
