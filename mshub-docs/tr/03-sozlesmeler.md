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
JSON Schema'sı [../schemas/manifest.schema.json](../schemas/manifest.schema.json)'a `make schema` ile
üretilir (elle düzenlenmez); manifestler `make validate-manifests` ile denetlenir. Geçersiz bir manifest
kataloğu bozmaz: öğe `mshub ls`'te `invalid` durumu ve hatasıyla görünür.

```yaml
name: sam3                     # = dizin adı (services/sam3); [a-z][a-z0-9-]*
kind: model                    # model | app
version: 0.1.0                 # imaj etiketi: mshub-sam3:0.1.0
title: SAM 3.1 — istemle kavram segmentasyonu
summary: Bir kavramın görüntüdeki her örneğini metin ya da örnek kutu istemiyle ayırır.
description: |                 # uzun yardım, markdown; `mshub info` gösterir
  …
tags: [segmentation, image]

gpu: true                      # tüm GPU'ları iste (Docker device request)
vram_gb: 6                     # hakem kullanır; öğe başına ölçülür
port: 8000                     # worker'ın / uygulama arayüzünün konteyner portu
idle_timeout: 10m              # süre | never   (uygulamalar: varsayılan never)
startup_timeout: 5m            # oluşturmadan healthz 200'e azami süre

weights:                       # HF cache'te denetlenir; mshub asla indirmez
  - repo: facebook/sam3.1
    allow_patterns: [sam3.1_multiplex.pt]   # isteğe bağlı, hf komutunda --include olur

mounts:
  - name: hf_cache             # host yolu MSHUB_MOUNT_HF_CACHE'ten (HF hub cache)
    target: /hf/hub
    mode: ro                   # ro | rw
  # - volume: mshub-comfyui-venv   # host yolu yerine adlandırılmış Docker volume
  #   target: /venv

env:                           # konteynerin sabit env'i (sır yok)
  HF_HUB_CACHE: /hf/hub
  HF_HUB_OFFLINE: "1"
  MSHUB_SAM3_REPO: facebook/sam3.1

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
- Hub isteği dosya parametresi olmasa da multipart gönderir (`params` dosya adı olmayan
  bir parçadır).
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

- Arayüzünü `0.0.0.0:${MSHUB_WORKER_PORT}`'ta sunar (hub bunu manifestteki `port`'a
  ayarlar); hub onu `127.0.0.1:<ui.host_port>`'a yayınlar.
- Sağlık: konteyner portunda `GET <ui.path>` `200` döner (hub `startup_timeout` dolana
  kadar yoklar).
- İş yok; hub sağlık yoklaması dışında istek göndermez.

## 4. Hub HTTP API'si (CLI → hub)

Taban adres `http://127.0.0.1:${MSHUB_HUB_PORT}`. Aksi yazmadıkça JSON. FastAPI üretilen
OpenAPI'yi `/openapi.json`'da da sunar. Hatalar: `{"code": "<kod>", "error": "<mesaj>",
"hint": "<ne yapmalı>"}`; aynı nesne işlerde `error` alanına yazılır.

| Yöntem ve yol | Amaç | Cevap |
|---|---|---|
| `GET /healthz` | hub ayakta | `200 {"status":"ok","version":…}` |
| `GET /api/catalog` | tüm öğeler | `[{name, kind, version, title, summary, tags, state, availability, weights: "present"\|"missing"\|"n/a", vram_gb}]`; geçersiz manifest: `{name, state: "invalid", error, availability}` |
| `GET /api/catalog/{name}` | tek öğe | tam manifest + `state`, `availability`, `weights` (`[{repo, present, command}]`, `command` = `hf download …`), `image`, `idle_seconds` |
| `POST /api/entries/{name}/build` | imajı derle (`?clean=true` önce öğeyi durdurur ve adlandırılmış volume'larını siler) | `202 {"job_id"}` — derleme sonucu olmayan bir iştir (`kind: "build"`); `message` son derleme satırıdır |
| `POST /api/entries/{name}/start` | ayakta olmasını sağla (gerekirse derler); gövde isteğe bağlı `{"keep": "30m", "evict": bool, "wait": bool}` | `200 {"state", "url"}` (`url` yalnız uygulamalarda dolu) — `ready` olunca döner |
| `POST /api/entries/{name}/stop` | konteyneri durdur ve kaldır (`busy` ise `409 entry_busy`) | `200 {"state"}` (`built`) |
| `GET /api/entries/{name}/logs?tail=200&follow=false` | konteyner logları; `follow=true` son satırlardan sonra yenilerini konteyner durana kadar akıtır; konteyner hatayla kaldırıldıysa saklanan son satırlar | `text/plain` |
| `GET /api/ps` | konteyneri olan öğeler | `{"entries": [{name, kind, state, since, last_used, idle_timeout, idle_left, vram_gb, url, error}], "vram_used_gb", "vram_budget_gb"}` |
| `POST /api/jobs` | yeni iş: multipart `entry`, `params` (JSON nesnesi), dosya parçaları (alan adı = parametre); isteğe bağlı `keep`, `evict`, `wait` (`true`/`false`) | `202 {"job_id"}`; parametre hatası anında `400 bad_params` |
| `GET /api/jobs/{id}` | iş durumu | `{id, entry, kind, state, message, error, params, files, created_at, started_at, finished_at, result_size}` |
| `GET /api/jobs/{id}/result` | sonuç | `application/zip` (`done` olana kadar `404 no_result`) |
| `DELETE /api/jobs/{id}` | kuyruktaki işi iptal et / bitmiş işi sonucuyla sil | `200 {"deleted": bool, "job"}`; çalışan iş `409 job_running` |

`availability` = `{"status": "ready"|"startable"|"blocked", "reason": <metin | null>}`: düz
bir `run` / `start` (`--evict` ve `--wait` olmadan) şu an ne yapar (02, kararlar/0011).
VRAM kararı hakemin tahliye planından gelir; yan etkisizdir.

Hata kodları (`code`) ve CLI çıkış kodu (§5):

| Kod | Ne zaman | CLI |
|---|---|---|
| `bad_params`, `bad_input` | hub parametreyi reddetti / worker `4xx` döndü | 2 |
| `weights_missing` | ağırlık HF cache'te yok; ipucu: `hf download …` komut(lar)ı | 4 |
| `vram_busy` | VRAM yetmiyor; mesaj kimin ne kadar tuttuğunu yazar, ipucu `--evict` / `--wait` | 4 |
| `mount_missing` | manifestteki bağlamanın `MSHUB_MOUNT_<AD>` env'i hub'a verilmemiş ya da boş | 4 |
| `build_failed` | derleme başarısız; mesaj derleme çıktısının son satırları | 5 |
| `start_timeout`, `start_failed`, `crashed` | sağlıklı olmadı / oluşturulamadı / kapandı; ipucu `mshub logs <ad>` | 5 |
| `infer_failed` | worker `5xx` döndü ya da ulaşılamadı; öğe `ready` kalır | 5 |
| `hub_restarted` | iş sürerken hub yeniden başladı | 5 |
| `not_found`, `job_not_found`, `no_result`, `invalid_manifest`, `not_a_model`, `entry_busy`, `job_running`, `not_running` | istek anında dönen HTTP hataları (`404` / `409` / `400`) | 2 |

## 5. CLI yüzü (kullanıcı → CLI)

```
mshub                                    durum tablosu (ls) + komut ipucu; yardım: mshub --help
mshub ls [--tag T]                       katalog tablosu: renkli durum + gerekçe, VRAM satırı
mshub info <ad>                          tam yardım (manifestten) + ağırlık durumu
mshub run <ad> [--<param> VALUE …] [--out DIR] [--keep DURATION] [--evict] [--wait] [--json]
mshub run <ad> --help                    öğenin parametreleri bayrak olarak
mshub open <ad> [--keep SÜRE] [--evict] [--wait] [--no-browser]
mshub start <ad> [--keep SÜRE] [--evict] [--wait]
mshub stop <ad>
mshub ps                                 çalışan öğeler, kalan boşta süresi, VRAM defteri
mshub logs <ad> [-f] [--tail N]
mshub build <ad> [--clean]
mshub docs [--out DOSYA]                 bütün katalog tek markdown yardım belgesi (vars. stdout)
```

- Durum noktası hub'ın `availability`'sidir: yeşil `ready`, turuncu `startable`, kırmızı
  `blocked`; gerekçe yanında. `info` ve `docs` aynı etiketi `status:` satırında yazar.
- Hub adresi host'taki `MSHUB_URL` kullanıcı env'inden gelir; varsayılanı yoktur, tanımlı
  değilse CLI `2` ile çıkar ve nasıl tanımlanacağını yazar.
- `run` bayrakları parametre tiplerinden kurulur: `bool` → `--<ad>` / `--no-<ad>`; `enum` →
  yalnız `choices`; `floats` → `10,20,30,40` ya da boşlukla ayrı değerler; `json` → JSON
  metni ya da `@dosya.json`; `file` → yol (CLI yükler, adı korunur). Verilmeyen parametre
  gönderilmez, varsayılanını hub doldurur. Kısaltılmış bayrak kabul edilmez.
- `--out` varsayılanı bulunulan klasör; yoksa oluşturulur. Var olan dosyanın üzerine
  yazılmaz: zip'teki yollardan biri `--out`'ta zaten varsa sonuç
  `<out>/<öğe>-<kısa-kimlik>/` altına açılır (kısa kimlik: iş kimliğinin son 8 karakteri,
  küçük harf). Hedefin dışına çıkan zip yolu reddedilir (`5`).
- CLI sonucu açınca işi hub'dan siler (`DELETE /api/jobs/{id}`); `MSHUB_JOB_RETENTION`
  yalnız indirilmemiş sonuçlar içindir.
- Ctrl+C iş beklerken: kuyruktaki iş iptal edilir; çalışan iş hub'da sürer (çalışan iş
  durdurulamaz). Çıkış `130`.
- `open` / `start`: imaj yoksa ve ağırlıklar tamsa önce derleme işini ilerlemesiyle
  gösterir, sonra başlatır (`POST …/start`). `open` adresi varsayılan tarayıcıda açar;
  modelde `open` kullanım hatasıdır.
- Çıkış kodları: `0` tamam, `2` kullanım / hatalı parametre, `3` hub'a ulaşılamıyor
  (ipucu: `make up`), `4` kabul hatası (ağırlık, VRAM, bağlama), `5` iş başarısız,
  `130` Ctrl+C. Hub hata kodlarının eşlemesi §4'teki tabloda.
- İlerleme ve hatalar stderr'e, sonuçlar stdout'a. Terminalde ilerleme tek satırlık bir
  göstergedir; terminal yoksa (boru, agent) her durum değişiminde bir satır basılır
  (derleme satırları hariç). `--json` stdout'a
  `{"job": <iş durumu nesnesi>, "out": <klasör | null>, "files": [<yollar>]}` basar
  (ASCII'ye kaçışlı; yollar mutlak, `/` ayraçlı); iş başarısızsa da basılır.

## 6. Docker kuralları

| Öğe | Değer |
|---|---|
| İmaj | `mshub-<ad>:<manifest sürümü>`; hub yerelde derler, `io.mshub.entry=<ad>` etiketiyle. Başarılı derlemeden sonra öğenin öteki imajları (eski sürümler, sahipsiz kalanlar) silinir; kullanımdaki atlanır |
| Konteyner | `mshub-<ad>` (öğe başına bir) |
| Ağ | `mshub` (kullanıcı tanımlı bridge, compose oluşturur; hub ve tüm öğeler) |
| Etiketler | `io.mshub.managed=true`, `io.mshub.entry=<ad>`, `io.mshub.kind=model\|app`, `io.mshub.idle_timeout=<saniye\|never>`, `io.mshub.vram_gb=<n>`, `io.mshub.started_at=<iso>` |
| GPU | Docker device request `count=-1, capabilities=[["gpu"]]` (= `--gpus all`) |
| Yeniden başlatma | yok — çöken öğe bir sonraki başlatmaya kadar `error`'da kalır |

## 7. Ortam değişkenleri

Compose'da hiçbiri varsayılan taşımaz ([05-calisma-kurallari.md](05-calisma-kurallari.md));
tam liste `.env.example`'da. Üç `MSHUB_MOUNT_COMFYUI_*` boş bırakılabilir (satır yine
bulunur): `comfyui` `blocked` olur, diğer öğeler etkilenmez. Diğerleri boş olamaz.

| Değişken | Kullanan | Anlamı |
|---|---|---|
| `MSHUB_HUB_TAG` | compose (versions.env) | hub imaj etiketi |
| `REGISTRY` | compose (versions.env) | isteğe bağlı imaj registry öneki; boş = yerel |
| `MSHUB_HUB_PORT` | compose, hub | API portu; konteynerde ve host'ta aynı, yalnız `127.0.0.1`'e yayınlanır |
| `MSHUB_JOBS_DIR`, `MSHUB_SRC_DIR`, `MSHUB_HF_CACHE_DIR` | hub | konteyner içi yollar (`/app/jobs`, `/src`, `/hf/hub`); compose'da sabit, `.env`'de değil |
| `MSHUB_SRC_HOST_DIR` | compose → hub ve `hub-test` `/src` (ro) | repo kökü; manifestler + derleme bağlamları (+ entegrasyon testleri) |
| `MSHUB_JOBS_HOST_DIR` | compose → hub `/app/jobs` | iş sonuçları |
| `MSHUB_JOB_RETENTION` | hub | ör. `24h` |
| `MSHUB_VRAM_BUDGET_GB` | hub | hub'ın dağıtabileceği GPU belleği |
| `MSHUB_REAP_INTERVAL` | hub | ör. `30s` |
| `MSHUB_NETWORK` | compose, hub | `mshub` |
| `MSHUB_MOUNT_HF_CACHE` | hub → öğeler; compose → hub `/hf/hub` (ro) | HF hub cache'in host yolu (`…/huggingface/hub`). HF home değil; token dosyası asla bağlanmaz |
| `MSHUB_MOUNT_COMFYUI_SRC` | hub → comfyui | isteğe bağlı; ComfyUI klasörü (kod, custom node'lar, `user/`, `input/`, `output/`) |
| `MSHUB_MOUNT_COMFYUI_MODELS` | hub → comfyui | isteğe bağlı; ComfyUI modeller klasörü |
| `MSHUB_MOUNT_COMFYUI_WORKFLOWS` | hub → comfyui | isteğe bağlı; ComfyUI iş akışları klasörü (salt-okur) |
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
