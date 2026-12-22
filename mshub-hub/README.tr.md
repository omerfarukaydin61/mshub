# mshub-hub

[English](README.md) · Türkçe

Katalog, derleme, yaşam döngüsü, GPU hakemliği, işler ve boşta toplama. Docker'la
konuşan tek süreç. Mimari ve sözleşmeler: [../mshub-docs/tr/01-mimari.md](../mshub-docs/tr/01-mimari.md),
[../mshub-docs/tr/03-sozlesmeler.md](../mshub-docs/tr/03-sozlesmeler.md).

Dil / çatı: Python 3.12, FastAPI, docker SDK, httpx2, pydantic (`uv`). Öğe imajlarını
imajdaki docker CLI + buildx derler (BuildKit).

## Modüller (`src/mshub_hub/`)

| Modül | İş |
|---|---|
| `config.py` | env → `Settings`; eksik ya da hatalı env açılışı durdurur |
| `manifest.py`, `schema.py` | manifest modeli, doğrulayıcı, JSON Schema |
| `catalog.py` | `services/*/mshub.yaml` keşfi (mtime ile yeniden yükleme), ağırlık varlığı |
| `docker_backend.py` | Docker'a tek kapı: derleme (CLI), çalıştırma, loglar, volume'lar |
| `supervisor.py` | öğe durumu ve erişilebilirliği (kararlar/0011), başlatma + sağlık, VRAM hakemi ve LRU tahliye, boşta toplama, sahiplenme |
| `jobs.py`, `params.py` | iş kuyruğu (öğe başına FIFO), worker'a iletme, sonuç saklama, parametre doğrulama |
| `app.py` | HTTP API'si (03 §4) |

## Çalıştırma

```bash
uv sync
uv run pytest                # birim testleri (sahte Docker ve worker'larla)
make -C .. test-integration  # gerçek Docker'a karşı entegrasyon testleri (konteynerde)
make -C .. build             # şemsiyeden: imajı derle + compose ile ayağa kaldır
curl 127.0.0.1:7700/healthz
```

Entegrasyon testleri `tests/integration/` altında, `integration` işaretiyle durur ve
`uv run pytest`'te atlanır. Compose'un `hub-test` servisi (`--profile test`) onları
`mshub` ağında, Docker soketi bağlı bir konteynerde koşar; `services/echo`'nun
`itest-*` kopyalarını derleyip çalıştırır ve sonunda siler.

## Ortam değişkenleri

Hepsi `docker-compose.yml`'den gelir; varsayılan yoktur, eksikse hub açılmaz. Boş bir
`MSHUB_MOUNT_*` tanımsız sayılır: onu isteyen öğe `blocked` olur.

| Değişken | Örnek | Açıklama |
|---|---|---|
| `MSHUB_HUB_PORT` | `7700` | dinleme portu (konteyner = host, yalnız 127.0.0.1) |
| `MSHUB_JOBS_DIR` | `/app/jobs` | iş dizinleri (`job.json`, girdiler, `result.zip`); hub yazar |
| `MSHUB_SRC_DIR` | `/src` | repo kökü, salt-okur: manifestler + öğe derleme bağlamları |
| `MSHUB_HF_CACHE_DIR` | `/hf/hub` | HF hub cache, salt-okur: ağırlık varlık denetimi |
| `MSHUB_JOB_RETENTION` | `24h` | bitmiş işlerin saklanma süresi (`never` = silinmez) |
| `MSHUB_VRAM_BUDGET_GB` | `15` | hub'ın dağıtabileceği GPU belleği (GB) |
| `MSHUB_REAP_INTERVAL` | `30s` | boşta toplayıcının ve saklama temizliğinin çalışma aralığı |
| `MSHUB_NETWORK` | `mshub` | hub ve öğelerin docker ağı |
| `MSHUB_MOUNT_<AD>` | `MSHUB_MOUNT_HF_CACHE=C:/Users/<kullanici>/.cache/huggingface/hub` | manifestteki `name: <ad>` bağlamasının host yolu; Docker'a bind kaynağı olarak gider |

Compose bugün dört bağlama verir: `MSHUB_MOUNT_HF_CACHE`, `MSHUB_MOUNT_COMFYUI_SRC`,
`MSHUB_MOUNT_COMFYUI_MODELS`, `MSHUB_MOUNT_COMFYUI_WORKFLOWS`; ComfyUI'ninkiler `.env`'de boş
kalabilir. Hub `MSHUB_MOUNT_` önekli her env'i okur; yeni bir bağlama `.env.example` +
`docker-compose.yml`'e eklenir, hub kodu değişmez.

## Uçlar

[03-sozlesmeler.md §4](../mshub-docs/tr/03-sozlesmeler.md#4-hub-http-apisi-cli--hub); canlı
OpenAPI: `http://127.0.0.1:7700/docs`.
