# Mimari

## Genel bakış

```
  PC'de herhangi bir klasör
  $ mshub run sam3 --image a.jpg --prompt car         $ mshub open comfyui
        │  HTTP  127.0.0.1:${MSHUB_HUB_PORT}                 │
        ▼                                                    ▼
 ┌──────────────────────── mshub-hub (sürekli açık, GPU'suz) ────────────────────┐
 │ katalog (repodaki */mshub.yaml dosyalarını salt-okur okur)                    │
 │ derleyici (öğe dizininden docker build)                                       │
 │ yaşam döngüsü (konteyner oluştur / sağlık bekle / durdur, yeniden başlayınca  │
 │   sahiplen)                                                                   │
 │ GPU hakemi (VRAM bütçesi, boştaki modelleri LRU tahliye)                      │
 │ işler (öğe başına kuyruk, worker'a ilet, zip sonucu sakla, saklama süresi)    │
 │ boşta toplayıcı (boşta kalma süresi dolan öğeleri durdurur)                   │
 └──────────┬──────────────────────────────┬─────────────────────────────────────┘
            │ docker.sock (Docker API)     │ "mshub" docker ağında HTTP
            ▼                              ▼
   ┌─────────────────┐   ┌─────────────────────┐   ┌──────────────────────────────┐
   │ mshub-sam3      │   │ mshub-hunyuan3d     │   │ mshub-comfyui (uygulama)     │
   │ worker, GPU     │   │ worker, GPU         │   │ GPU, arayüz → 127.0.0.1:8188 │
   │ /hf/hub (ro)    │   │ /hf/hub (ro)        │   │ ComfyUI klasörünü bağlar     │
   └─────────────────┘   └─────────────────────┘   └──────────────────────────────┘
```

## Bileşenler

| Dizin | Tür | Rol | Nasıl çalışır |
|---|---|---|---|
| [`mshub-hub`](../../mshub-hub) | servis | Katalog, derleme, yaşam döngüsü, GPU hakemliği, işler, boşta toplama. Docker'la konuşan tek süreç | compose servisi, sürekli açık |
| [`mshub-cli`](../../mshub-cli) | host aracı | `mshub` komutu; hub'ın ince HTTP istemcisi; girdileri yükler, sonuçları indirir, tarayıcıyı açar | host'a `uv tool install` ile kurulur |
| [`services/echo`](../../services/echo) | model öğesi (CPU) | Test öğesi: parametreleri ve dosyaları geri döndürür, istenirse bekler / hata verir. Tüm yaşam döngüsünü GPU ve ağırlık olmadan çalıştırır | hub oluşturur |
| [`services/sam3`](../../services/sam3) | model öğesi (GPU) | SAM 3.1 segmentasyonu | hub oluşturur |
| [`services/hunyuan3d`](../../services/hunyuan3d) | model öğesi (GPU) | görüntü → 3B: şekil Hunyuan3D-2.1, doku Hunyuan3D-2.0 (karar 0010) | hub oluşturur |
| [`services/sam3d`](../../services/sam3d) | model öğesi (GPU) | görüntü + maske → nesnenin 3B'si, SAM 3D Objects (karar 0012; Faz 8, sürüyor) | hub oluşturur |
| [`services/comfyui`](../../services/comfyui) | uygulama öğesi (GPU) | Host'taki mevcut klasörün etrafında ComfyUI çalışma ortamı | hub oluşturur |
| [`mshub-docs`](..) | belgeler | Bu belge seti | — |

### Neden bu sınırlar

- **Hub CLI'dan ayrı.** İki CLI çağrısı arasında boşta sayaçlarını, öğe başına iş
  kuyruğunu ve VRAM defterini tutacak bir şey ayakta kalmalı; CLI süreci kapanır. Bu
  durumu bir serviste tutmak, aynı anda `mshub` çalıştıran iki terminalin ikisinin
  birden `sam3`'ü başlatmasını ya da GPU'yu aşırı doldurmasını da önler
  ([kararlar/0002](kararlar/0002-hub-daemon-ve-cli.md)).
- **CLI host'ta, Docker'da değil.** Kullanıcı hangi klasördeyse orada dosya okuyup
  yazmalı ve tarayıcıyı açmalı; bir konteynere bütün disk bağlanmalıydı. CLI'da
  state ya da manifestten argüman üretmenin ötesinde iş mantığı yoktur.
- **Model/uygulama başına bir bileşen, hepsi `services/` altında.** Kökte yalnız
  platformun kendi parçaları durur (hub, CLI, belgeler); hub'ın sunduğu öğeler tek klasörde
  toplanır, katalog da orayı tarar ([kararlar/0003](kararlar/0003-manifest-tabanli-ogeler.md)). Her birinin kendi bağımlılık yığını var (torch
  sürümü, CUDA eklentileri, sistem kütüphaneleri); bunlar birbirine sızmamalı. Her
  imaj bağımsız derlenir, sürümlenir ve bozulur. Hub onların kodunu import etmez;
  yalnız manifest dosyasını okur ve HTTP ile konuşur
  ([kararlar/0003](kararlar/0003-manifest-tabanli-ogeler.md)).
- **Öğeler compose servisi değil.** Compose servisleri `up`'ta başlatır ve ayakta tutar.
  Öğelerin ise istek gelince başlaması, boşta durması ve VRAM için tahliye edilmesi
  gerekir. Bu yaşam döngüsünü hub Docker API'siyle yönetir. Bir öğenin nasıl
  çalıştığının tek tarifi manifesttir; compose dosyasında ikinci bir kopyası yoktur.
- **`echo` öğesi var**, çünkü hub ve CLI saniyeler içinde, CPU'da ve ağırlıksız uçtan
  uca geliştirilip test edilebilmeli: derle → başlat → sağlık → iş → sonuç → boşta
  durdur → tahliye. Hub'ın entegrasyon testi düzeneği olarak kalır.
- **Ortak worker kütüphanesi yok.** Worker sözleşmesi küçük (iki HTTP ucu); her worker
  onu birkaç düzine satırla gerçekler. Ortak bir paket her worker imajını onun tek bir
  sürümüne bağlardı ([kararlar/0007](kararlar/0007-her-yerde-python.md)).

### Bağımlılık yönü

```
mshub-cli ──HTTP──▶ mshub-hub ──Docker API──▶ Docker Desktop
                        │  ──HTTP (worker sözleşmesi)──▶ model öğeleri
                        │  ──okur (ro)──▶ */mshub.yaml, HF cache
                        └─ ──sağlık yoklaması──▶ uygulama öğeleri
```

Öğeler hub'ı ya da birbirini çağırmaz. CLI ne Docker'la ne de bir öğeyle doğrudan
konuşur. Tek istisna, hub'ın döndürdüğü arayüz adresini tarayıcının açmasıdır.

## Veri akışları

### `mshub run <model> …`

1. CLI öğenin manifestini hub'dan alır (`GET /api/catalog/<ad>`) ve argüman
   ayrıştırıcısını `params`'tan kurar. `--help` burada biter.
2. CLI `params`'ı (JSON) ve dosya parametrelerini yükler (`POST /api/jobs`); hub bir iş
   kimliği döner.
3. Hub işi öğenin kuyruğuna alır. Öğe çalışmıyorsa:
   a. ağırlıklar HF cache'te yoksa → iş, `hf download` komutuyla hata verir (derlemeye
      girmeden);
   b. imaj yoksa → öğe dizininden derler (iş durumu `building`). Derlemeyi hub
      imajındaki docker CLI + buildx yapar (BuildKit): öğe Dockerfile'ları
      `RUN --mount=type=cache` kullanır, docker SDK'nın eski derleyicisi bunu desteklemez.
      Başarılı derlemeden sonra öğenin eski sürüm ve sahipsiz imajları silinir;
   c. VRAM bütçesi aşılıyorsa → boştaki modelleri LRU tahliye eder; yine yetmezse
      tutanların listesiyle hata verir (CLI `--wait` verdiyse bekler);
   d. konteyneri `mshub` ağında oluşturur, `GET /healthz` = 200 olana kadar bekler
      (durum `starting`).
4. Hub işi worker'a iletir (`POST /api/infer`, multipart), dönen zip'i işler dizininde
   saklar. Öğenin boşta sayacı yeniden başlar.
5. CLI `GET /api/jobs/<id>`'yi yoklar (durum değişimlerini basar), sonra
   `GET /api/jobs/<id>/result`'ı indirir, `--out`'a (varsayılan: bulunulan klasör) var
   olan dosyaların üzerine yazmadan açar ve işi hub'dan siler.

### `mshub open <uygulama>`

İmaj yoksa CLI önce derleme işini başlatır ve ilerlemesini gösterir (ağırlıklar eksikse
atlar; hub zaten derlemeden reddeder). Sonra `POST /api/entries/<ad>/start`: 3a–3d
adımlarının aynısı (portu `127.0.0.1:<host_port>`'a yayınlayarak). Hub arayüz adresini
döner, CLI onu varsayılan tarayıcıda açar. Uygulamaların işi yoktur.

### Boşta toplama ve tahliye

Hub her `MSHUB_REAP_INTERVAL`'de, `last_used + idle_timeout` süresi geçmiş ve çalışan
işi olmayan öğeleri durdurur. VRAM için tahliye aynı durdurma yolunu kullanır.
Uygulamaların varsayılan boşta süresi `never`'dır; yalnız `mshub stop` ya da `--evict`
ile durdurulurlar ([kararlar/0006](kararlar/0006-gpu-paylasimi.md)).

### Hub yeniden başlarsa

Hub veritabanı tutmaz. Açılışta `io.mshub.managed=true` etiketli konteynerleri listeler
ve sahiplenir: öğe adı, başlama zamanı ve boşta süresi etiketlerden gelir, `last_used`
şimdiye ayarlanır. Hub durduğu anda süren işler kaybolur; CLI'ları hata alır.

## Veri, state ve cache

| Ne | Nerede (host) | Sahibi (yazan) | Okuyanlar | Tür | Saklama |
|---|---|---|---|---|---|
| İş sonuçları (zip) | `MSHUB_JOBS_HOST_DIR` → hub `/app/jobs` | hub | HTTP ile CLI | yeniden üretilebilir çıktı | `MSHUB_JOB_RETENTION` sonra silinir |
| Model ağırlıkları | HF hub cache, `MSHUB_MOUNT_HF_CACHE` | **kullanıcı** (`hf download`) | hub (varlık denetimi), model öğeleri | büyük cache | mshub hiç dokunmaz |
| Repo (manifestler, derleme bağlamları) | `MSHUB_SRC_HOST_DIR` → hub `/src` (ro) | geliştirici (git) | hub | kaynak | — |
| ComfyUI kodu, custom node'lar, kullanıcı verisi, çıktılar | `MSHUB_MOUNT_COMFYUI_SRC` | kullanıcı + ComfyUI(-Manager) | comfyui öğesi | kullanıcı state'i | mshub hiç dokunmaz |
| ComfyUI modelleri | `MSHUB_MOUNT_COMFYUI_MODELS` | kullanıcı | comfyui öğesi (ro) | büyük cache | dokunulmaz |
| ComfyUI iş akışları | `MSHUB_MOUNT_COMFYUI_WORKFLOWS` | kullanıcı | comfyui öğesi (ro) | kullanıcı verisi | dokunulmaz |
| ComfyUI Python ortamı | adlandırılmış volume `mshub-comfyui-venv` | comfyui öğesi | comfyui öğesi | yeniden kurulabilir cache | `mshub build comfyui --clean` ile silinir |
| Çalışan öğe durumu | konteyner etiketleri + hub belleği | hub | hub | geçici | hub açılışında yeniden kurulur |

mshub'ın sahip olduğu, yeniden üretilemeyen bir state yoktur. İşler dizini kaybolursa
yalnız henüz indirilmemiş sonuçlar kaybolur.

## Dağıtım topolojisi

Tek host ([06-ortam.md](06-ortam.md)). `docker compose up -d` yalnız `mshub-hub`'ı başlatır
(`restart: unless-stopped`; Docker Desktop'la birlikte geri gelir). Tüm öğe
konteynerlerini hub, compose'un oluşturduğu kullanıcı tanımlı `mshub` bridge ağında
oluşturur. Host'a yalnız iki tür port açılır, ikisi de `127.0.0.1`'e bağlı: hub API'si
ve uygulama arayüzleri. Model worker'ları port yayınlamaz.

Hub `/var/run/docker.sock`'u bağlar; bu Docker üzerinde root'a denk yetkidir. Bunu kabul
edilebilir kılan iki koşul var: hub yalnız `127.0.0.1`'i dinler ve PC'nin tek bir
kullanıcısı vardır.
