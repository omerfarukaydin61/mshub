# services/echo

[English](README.md) · Türkçe

Test öğesi (CPU): parametreleri ve girdi dosyalarını zip'te geri döner; `sleep` ve `fail` ile yavaş ve başarısız işi taklit eder. Hub'ın entegrasyon testi düzeneği ve worker sözleşmesinin referans gerçeklemesi.

Tür: **model öğesi** — compose servisi değildir; hub `mshub.yaml`'a göre derler, başlatır ve
durdurur (imaj ve konteyner adı `mshub-echo`; [../../mshub-docs/tr/kararlar/0003-manifest-tabanli-ogeler.md](../../mshub-docs/tr/kararlar/0003-manifest-tabanli-ogeler.md)).
Gerçekleme: Faz 1 ([../../mshub-docs/tr/04-yol-haritasi.md](../../mshub-docs/tr/04-yol-haritasi.md)).

## Çalıştırma

```bash
uv sync && uv run pytest                     # bu dizinde: birim testleri
mshub info echo                              # hub üzerinden (Faz 3)
mshub run echo --msg merhaba --file ./ornek.txt
# hub dışı deneme (iş sonunda imajı silin):
docker build -t mshub-echo:dev .
docker run --rm -p 127.0.0.1:18000:8000 -e MSHUB_WORKER_PORT=8000 -e MSHUB_ECHO_LOAD_DELAY=2s mshub-echo:dev
```

Yeni bir worker yazarken bu dizindeki `src/mshub_echo/app.py` kopyalanacak iskelettir
(sözleşme: [03-sozlesmeler.md §2](../../mshub-docs/tr/03-sozlesmeler.md#2-worker-sözleşmesi-hub--model-öğesi)).

## Ortam değişkenleri

Hub, konteyneri oluştururken manifestten verir.

| Değişken | Örnek | Açıklama |
|---|---|---|
| `MSHUB_WORKER_PORT` | `8000` | dinleme portu |
| `MSHUB_ECHO_LOAD_DELAY` | `2s` | sahte model yükleme süresi (`/healthz` bu süre 503) |

## Uçlar

- `GET /healthz` — model yüklenince 200, öncesinde 503.
- `POST /api/infer` — multipart `params` + dosyalar → zip ([03-sozlesmeler.md §2](../../mshub-docs/tr/03-sozlesmeler.md#2-worker-sözleşmesi-hub--model-öğesi)).
