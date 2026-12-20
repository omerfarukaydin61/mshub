# mshub-hub

Katalog, derleme, yaşam döngüsü, GPU hakemliği, işler ve boşta toplama. Docker'la
konuşan tek süreç. Mimari ve sözleşmeler: [../mshub-docs/01-mimari.md](../mshub-docs/01-mimari.md),
[../mshub-docs/03-sozlesmeler.md](../mshub-docs/03-sozlesmeler.md).

Dil / çatı: Python 3.12, FastAPI, docker SDK, pydantic (`uv`).

## Çalıştırma

```bash
uv sync                      # kurulum (Faz 2)
uv run pytest                # birim testleri
make -C .. build             # şemsiyeden: imajı derle + compose ile ayağa kaldır
curl 127.0.0.1:7700/healthz
```

## Ortam değişkenleri

Hepsi `docker-compose.yml`'den gelir; varsayılan yoktur, eksikse hub açılmaz.

| Değişken | Örnek | Açıklama |
|---|---|---|
| `MSHUB_HUB_PORT` | `7700` | dinleme portu (konteyner = host, yalnız 127.0.0.1) |
| `MSHUB_JOBS_DIR` | `/app/jobs` | iş sonuçları (zip); hub yazar |
| `MSHUB_SRC_DIR` | `/src` | repo kökü, salt-okur: manifestler + öğe derleme bağlamları |
| `MSHUB_HF_CACHE_DIR` | `/hf/hub` | HF hub cache, salt-okur: ağırlık varlık denetimi |
| `MSHUB_JOB_RETENTION` | `24h` | iş sonuçlarının saklanma süresi |
| `MSHUB_VRAM_BUDGET_GB` | `15` | hub'ın dağıtabileceği GPU belleği (GB) |
| `MSHUB_REAP_INTERVAL` | `30s` | boşta toplayıcının çalışma aralığı |
| `MSHUB_NETWORK` | `mshub` | hub ve öğelerin docker ağı |
| `MSHUB_SRC_HOST_DIR` | `C:/Users/<kullanici>/mshub-platform` | repo kökünün host yolu (öğe derlemesi için) |
| `MSHUB_MOUNT_HF_CACHE` | `C:/Users/<kullanici>/.cache/huggingface/hub` | öğelere `hf_cache` bağlaması |
| `MSHUB_MOUNT_COMFYUI_SRC` | `C:/Users/<kullanici>/Desktop/comfy-ui/ComfyUI` | öğelere `comfyui_src` bağlaması |
| `MSHUB_MOUNT_COMFYUI_MODELS` | `C:/Users/<kullanici>/Desktop/comfy-ui/ComfyUI-models` | öğelere `comfyui_models` bağlaması |

## Uçlar

- `GET /healthz` — sağlık.
- `/api/*` — [03-sozlesmeler.md §4](../mshub-docs/03-sozlesmeler.md#4-hub-http-apisi-cli--hub) (Faz 2).
