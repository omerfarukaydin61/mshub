# Sözleşmeler

Bileşenlerin konuştuğu her yüzey. Terimler [02-kavramlar.md](02-kavramlar.md)'de.

1. Manifest (`mshub.yaml`)
2. Worker sözleşmesi (hub → model öğesi)
3. Uygulama sözleşmesi (hub → uygulama öğesi)
4. Hub HTTP API'si (CLI → hub)
5. CLI yüzü (kullanıcı → CLI)
6. Docker kuralları (adlar, etiketler, ağ)
7. Ortam değişkenleri
8. Sürümleme ve uyumluluk

## 1. Manifest (`mshub.yaml`)

Her öğe dizininin (`services/<ad>/`) kökünde durur. Hub onu `mshub-hub` içindeki bir pydantic
modeliyle doğrular (`mshub-hub/src/mshub_hub/manifest.py`); o model tek doğruluk kaynağıdır.
JSON Schema'sı [semalar/manifest.schema.json](semalar/manifest.schema.json)'a `make schema` ile
üretilir (elle düzenlenmez); manifestler `make validate-manifests` ile denetlenir. Geçersiz bir manifest
kataloğu bozmaz: öğe `mshub ls`'te `invalid` durumu ve hatasıyla görünür.

```yaml
name: sam3                     # = dizin adı (services/sam3); [a-z][a-z0-9-]*
kind: model                    # model | app
version: 0.1.0                 # imaj etiketi: mshub-sam3:0.1.0
title: SAM 3 — istemle kavram segmentasyonu
summary: Bir kavramın görüntüdeki her örneğini metin, kutu ya da nokta istemiyle ayırır.
description: |                 # uzun yardım, markdown; `mshub info` gösterir
  …
tags: [segmentation, image]

gpu: true                      # tüm GPU'ları iste (Docker device request)
vram_gb: 8                     # tahmin, hakem kullanır; öğe başına ölçülür
port: 8000                     # worker'ın / uygulama arayüzünün konteyner portu
idle_timeout: 10m              # süre | never   (uygulamalar: varsayılan never)
startup_timeout: 5m            # oluşturmadan healthz 200'e azami süre

weights:                       # HF cache'te denetlenir; mshub asla indirmez
  - repo: facebook/sam3
    # allow_patterns: ["*.safetensors", "*.json"]   # isteğe bağlı, hf komutunda gösterilir

mounts:
  - name: hf_cache             # host yolu MSHUB_MOUNT_HF_CACHE'ten (HF hub cache)
    target: /hf/hub
    mode: ro                   # ro | rw
  # - volume: mshub-comfyui-venv   # host yolu yerine adlandırılmış Docker volume
  #   target: /venv

env:                           # konteynerin sabit env'i (sır yok)
  HF_HUB_CACHE: /hf/hub
  HF_HUB_OFFLINE: "1"

params:                        # yalnız modeller
  - name: image
    type: file                 # file|string|int|float|bool|enum|floats|json
    required: true
    help: Girdi görüntüsü (jpg, png, webp)
  - name: prompt
    type: string
    help: Ayrılacak kavram, ör. "yellow school bus"
  - name: threshold
    type: float
    default: 0.5
    help: En düşük örnek skoru

outputs:                       # yalnız belge amaçlı
  - path: result.json
    help: Kutu, skor ve maske dosya adıyla örnekler
  - path: masks/*.png
  - path: overlay.png

ui:                            # yalnız uygulamalar
  host_port: 8188              # 127.0.0.1'e yayınlanır
  path: /                      # sağlık yoklaması + adres yolu

examples:
  - cmd: mshub run sam3 --image street.jpg --prompt "car"
    help: Görüntüdeki bütün arabalar
```

Kurallar:
- `name` öğe dizininin adına eşittir (`services/<name>/`); `version` imaj etiketidir.
- `hub` adı ayrılmıştır. Parametre adları CLI bayraklarıyla (`out`, `keep`, `evict`, `wait`,
  `json`, `help`) çakışamaz. `MSHUB_WORKER_PORT` env'ini hub verir, manifest veremez.
- `gpu: true` ise `vram_gb > 0`, `gpu: false` ise `vram_gb: 0`. `kind: app` `ui` ister ve
  parametre taşımaz; `ui` yalnız uygulamalarda olur.
- Varsayılan boşta süresi: model `10m`, uygulama `never`. `startup_timeout` `never` olamaz.
- `file` parametresi, parametre adıyla adlandırılmış bir multipart parçası olarak yüklenir.
- Manifestlerde host yolu ve sır bulunmaz.
- Süreler: `<n>s|m|h` ya da `never`.

## 2. Worker sözleşmesi (hub → model öğesi)

Konteyner `0.0.0.0:${MSHUB_WORKER_PORT}`'u dinler (hub bunu manifestteki `port`'a
ayarlar). Loglar stdout/stderr'e gider. `SIGTERM`'de 10 sn içinde kapanır.

| Yöntem ve yol | İstek | Cevap |
|---|---|---|
| `GET /healthz` | — | model yüklenince `200 {"status":"ready"}`; öncesinde `503 {"status":"loading","message":…}`. Yüklenirken de cevap vermeli |
| `POST /api/infer` | `multipart/form-data`: `params` parçası = JSON nesnesi; her `file` parametresi için bir parça, alan adı = parametre adı, özgün dosya adı korunur | `200 application/zip`; `4xx` / `5xx` `application/json {"error": "<mesaj>"}` |

Sonuç zip'i:
- her zaman `result.json` içerir (worker tanımlı nesne; en az `{"outputs": [<yollar>]}`),
- artı manifestin belgelediği yollarda çıktı dosyaları.

Kurallar:
- Aynı anda tek istek; hub sıraya koyar. Eşzamanlı ikinci istek `409` alabilir.
- Multipart parça sınırı büyük dosyaları kabul edecek kadar yüksek olmalı: Starlette/FastAPI'de
  `request.form()`'un varsayılan `max_part_size`'ı 1 MB'tır; referans gerçekleme (`services/echo`)
  bunu 1 GB'a çıkarır.
- Parametreler hub tarafından doğrulanmış ve varsayılanları doldurulmuş gelir. Worker
  anlamca yanlış girdiyi yine `400` ve CLI'ın basacağı bir mesajla reddeder.
- Worker yalnız `/tmp`'ye yazar; ağırlıkları yalnız bağlanmış yollardan okur
  (`HF_HUB_OFFLINE=1`: eksik dosya hatadır, asla indirme değildir).
- `4xx` = kullanıcının girdisi; `5xx` = model başarısız. İkisinde de konteyner ayakta kalır.
  Çökme (konteynerin kapanması) öğeyi `error`'a düşürür.

## 3. Uygulama sözleşmesi (hub → uygulama öğesi)

- Arayüzünü `0.0.0.0:<port>`'ta sunar; hub onu `127.0.0.1:<ui.host_port>`'a yayınlar.
- Sağlık: konteyner portunda `GET <ui.path>` `200` döner (hub `startup_timeout` dolana
  kadar yoklar).
- İş yok; hub sağlık yoklaması dışında istek göndermez.

## 4. Hub HTTP API'si (CLI → hub)

Taban adres `http://127.0.0.1:${MSHUB_HUB_PORT}`. Aksi yazmadıkça JSON. FastAPI üretilen
OpenAPI'yi `/openapi.json`'da da sunar. Hatalar: `{"error": "<mesaj>", "hint": "<ne yapmalı>"}`.

| Yöntem ve yol | Amaç | Cevap |
|---|---|---|
| `GET /healthz` | hub ayakta | `200 {"status":"ok","version":…}` |
| `GET /api/catalog` | tüm öğeler | `[{name, kind, version, title, summary, tags, state, weights: "present"\|"missing"\|"n/a", vram_gb}]` |
| `GET /api/catalog/{name}` | tek öğe | tam manifest + `state`, `weights` (repo başına present/missing + `hf download` komutu), `image` |
| `POST /api/entries/{name}/build` | imajı derle (`?clean=true` adlandırılmış volume'ları da siler) | `202 {"job_id"}` — derleme sonucu olmayan bir iştir |
| `POST /api/entries/{name}/start` | ayakta olmasını sağla; gövde `{"keep": "30m"?, "evict": bool, "wait": bool}` | `200 {"state", "url"?}` (`url` uygulamalarda) — `ready` olunca döner |
| `POST /api/entries/{name}/stop` | konteyneri durdur ve kaldır | `200 {"state":"built"}` |
| `GET /api/entries/{name}/logs?tail=200` | konteyner logları | `text/plain` |
| `GET /api/ps` | çalışan öğeler | `[{name, kind, state, since, last_used, idle_left, vram_gb, url?}]` + `{"vram_used_gb", "vram_budget_gb"}` |
| `POST /api/jobs` | yeni iş: multipart `entry`, `params` (JSON), dosya parçaları; isteğe bağlı `keep`, `evict`, `wait` | `202 {"job_id"}` |
| `GET /api/jobs/{id}` | iş durumu | `{id, entry, state, message, error?, created_at, started_at, finished_at, result_size?}` |
| `GET /api/jobs/{id}/result` | sonuç | `application/zip` (`done` olana kadar `404`) |
| `DELETE /api/jobs/{id}` | kuyruktaki işi iptal et / sonucu sil | `200` |

Kabul hataları (iş `error`'ı olarak ya da `start`'ta `409` ile döner):
- `weights_missing` — ipucu: `hf download …` komut(lar)ı.
- `vram_busy` — ipucu: kimin ne kadar tuttuğu ve `--evict` / `--wait`.
- `build_failed`, `start_timeout`, `crashed` — ipucu: `mshub logs <ad>`.

## 5. CLI yüzü (kullanıcı → CLI)

```
mshub ls [--tag T]                       katalog tablosu
mshub info <ad>                          tam yardım (manifestten) + ağırlık durumu
mshub run <ad> [--<param> D …] [--out DİZİN] [--keep SÜRE] [--evict] [--wait] [--json]
mshub run <ad> --help                    öğenin parametreleri bayrak olarak
mshub open <ad> [--keep SÜRE] [--evict] [--no-browser]
mshub start|stop <ad>                    açık yaşam döngüsü
mshub ps                                 çalışan öğeler, kalan boşta süresi, VRAM defteri
mshub logs <ad> [-f] [--tail N]
mshub build <ad> [--clean]
mshub docs [--out DOSYA]                 bütün katalog tek markdown yardım belgesi olarak
```

- Hub adresi host'taki `MSHUB_URL` ortam değişkeninden gelir.
- `--out` varsayılanı: bulunulan klasör. Var olan çıktı dosyalarının üzerine yazılmaz:
  `result.json` zaten varsa CLI `<out>/<öğe>-<kısa-iş-kimliği>/` altına yazar.
- Çıkış kodları: `0` tamam, `2` kullanım / hatalı parametre, `3` hub'a ulaşılamıyor,
  `4` kabul hatası (ağırlık, VRAM), `5` iş başarısız.
- `--json` iş durumu nesnesini ve açılan dosya listesini JSON basar (script'ler için).

## 6. Docker kuralları

| Öğe | Değer |
|---|---|
| İmaj | `mshub-<ad>:<manifest sürümü>` (`REGISTRY` doluysa `${REGISTRY}/` önekiyle) |
| Konteyner | `mshub-<ad>` (öğe başına bir) |
| Ağ | `mshub` (kullanıcı tanımlı bridge, compose oluşturur; hub ve tüm öğeler) |
| Etiketler | `io.mshub.managed=true`, `io.mshub.entry=<ad>`, `io.mshub.kind=model\|app`, `io.mshub.idle_timeout=<saniye\|never>`, `io.mshub.vram_gb=<n>`, `io.mshub.started_at=<iso>` |
| GPU | Docker device request `count=-1, capabilities=[["gpu"]]` (= `--gpus all`) |
| Yeniden başlatma | yok — çöken öğe bir sonraki başlatmaya kadar `error`'da kalır |

## 7. Ortam değişkenleri

Compose'da hiçbiri varsayılan taşımaz ([05-calisma-kurallari.md](05-calisma-kurallari.md));
tam liste `.env.example`'da.

| Değişken | Kullanan | Anlamı |
|---|---|---|
| `MSHUB_HUB_TAG` | compose (versions.env) | hub imaj etiketi |
| `REGISTRY` | compose (versions.env) | isteğe bağlı imaj registry öneki; boş = yerel |
| `MSHUB_HUB_PORT` | compose, hub | API portu; konteynerde ve host'ta aynı, yalnız `127.0.0.1`'e yayınlanır |
| `MSHUB_JOBS_DIR`, `MSHUB_SRC_DIR`, `MSHUB_HF_CACHE_DIR` | hub | konteyner içi yollar (`/app/jobs`, `/src`, `/hf/hub`); compose'da sabit, `.env`'de değil |
| `MSHUB_SRC_HOST_DIR` | compose → hub `/src` (ro) | repo kökü; manifestler + derleme bağlamları |
| `MSHUB_JOBS_HOST_DIR` | compose → hub `/app/jobs` | iş sonuçları |
| `MSHUB_JOB_RETENTION` | hub | ör. `24h` |
| `MSHUB_VRAM_BUDGET_GB` | hub | hub'ın dağıtabileceği GPU belleği |
| `MSHUB_REAP_INTERVAL` | hub | ör. `30s` |
| `MSHUB_NETWORK` | compose, hub | `mshub` |
| `MSHUB_MOUNT_HF_CACHE` | hub → öğeler; compose → hub `/hf/hub` (ro) | HF hub cache'in host yolu (`…/huggingface/hub`). HF home değil; token dosyası asla bağlanmaz |
| `MSHUB_MOUNT_COMFYUI_SRC` | hub → comfyui | ComfyUI klasörü (kod, custom node'lar, `user/`, `input/`, `output/`) |
| `MSHUB_MOUNT_COMFYUI_MODELS` | hub → comfyui | ComfyUI modeller klasörü |
| `MSHUB_URL` | CLI (host env) | hub taban adresi |

`MSHUB_MOUNT_*`'taki host yollarını hub, Docker API'sine olduğu gibi bind kaynağı olarak
verir; biçim `C:/Users/…` ([06-ortam.md](06-ortam.md)).

## 8. Sürümleme ve uyumluluk

- Hub API'si sürümsüzdür (tek tüketici, aynı repo). API'de, worker sözleşmesinde ya da
  manifest biçiminde bir değişiklik hub'ı, CLI'ı, etkilenen her öğeyi ve bu belgeyi
  **aynı commit'te** günceller. Eski biçim kaldırılır; uyumluluk katmanı yoktur
  ([05-calisma-kurallari.md](05-calisma-kurallari.md#uyumluluk-politikası)).
- Bileşenler `<bileşen>/vX.Y.Z` tag'leriyle yayınlanır; öğe imaj etiketleri manifestteki
  `version`'dan gelir.
