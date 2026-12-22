# CLAUDE.md

## Bu repo nedir

`mshub-platform`, **mshub — model ve servis merkezi** için tek repolu orkestrasyon
şemsiyesidir. Bu PC'deki ML modellerini ve servislerini, `mshub` CLI'ıyla herhangi bir
klasörden, istek gelince açılan Docker konteynerlerinde çalıştırır. Kökte iş kodu **yoktur**;
bileşenler bu reponun alt dizinleridir (kendi `.git`'leri yok): platformun kendi parçaları
kökte (`mshub-hub`, `mshub-cli`, `mshub-docs`), hub'ın sunduğu öğeler `services/<ad>/` altında.

## Belgeler: tek kaynak, önce oku

Amaç, kapsam, mimari, kavramlar, sözleşmeler, yol haritası ve kararlar `mshub-docs/`
altındadır; bu dosya yalnız çalıştırma özetidir. Her oturumda:

1. `mshub-docs/README.md` → `DURUM.md` → yol haritasında aktif faz → ilgili belgeler.
2. Yalnız yol haritasındaki görevler yapılır. Plana olmayan iş önce plana girer;
   kapsamı, sözleşmeyi ya da bir kararı değiştiriyorsa önce kullanıcı onayı + karar kaydı.
3. Her iş adımı sonunda görev işaretlenir ve `DURUM.md` güncellenir; sözleşme ya da
   mimari değiştiyse ilgili belge aynı işte düzelir. Faz geçişi kullanıcı onayıyla.

## Bileşenler (bu reponun alt dizinleri)

| Yol | Rol | Yığın | Nasıl çalışır |
|---|---|---|---|
| `mshub-docs` | tek kaynak belgeler | markdown | — |
| `mshub-hub` | katalog, derleme, yaşam döngüsü, GPU hakemliği, işler, boşta toplama; Docker'la konuşan tek süreç | Python 3.12 / FastAPI + docker SDK | compose servisi, `127.0.0.1:${MSHUB_HUB_PORT}` |
| `mshub-cli` | `mshub` komutu; hub'ın ince HTTP istemcisi; agent skill'i (`skill/`) | Python / httpx2 + rich | host'a `uv tool install` |
| `services/echo` | CPU test öğesi; worker sözleşmesinin referansı | Python / FastAPI | hub oluşturur |
| `services/sam3` | SAM 3.1 segmentasyonu (GPU) | Python / PyTorch 2.10 cu128 (karar 0009) | hub oluşturur |
| `services/hunyuan3d` | görüntü → 3B: şekil Hunyuan3D-2.1, doku 2.0 (GPU) | Python / PyTorch (karar 0010) | hub oluşturur |
| `services/sam3d` | görüntü + maske → nesnenin 3B'si, SAM 3D Objects (GPU; Faz 8, sürüyor) | Python / PyTorch 2.8 cu128 (karar 0012) | hub oluşturur |
| `services/comfyui` | mevcut ComfyUI klasörünün çalışma ortamı (GPU, arayüz :8188) | Python / PyTorch 2.11 cu130 (karar 0008) | hub oluşturur |

**Öğeler (`echo`, `sam3`, `hunyuan3d`, `sam3d`, `comfyui`) compose servisi değildir**: hub
`services/<ad>/mshub.yaml`'ı okur, imajı o dizinden derler, konteyneri Docker API'siyle
açar ve kapatır (`mshub-docs/kararlar/0003`). Yeni model = yeni `services/<ad>/` dizini
(Dockerfile + worker + `mshub.yaml`); hub ve CLI değişmez.

Bir bileşende mi çalışıyorsun? Yalnız o dizinin içinde kal: başka bileşenin kodunu
import etme, göreli yolla başka dizine uzanma. Sözleşmenin iki tarafı birlikte
değişiyorsa ikisi ve ilgili belge aynı commit'e girer.

## Sözleşme yüzeyi (`mshub-docs/03-sozlesmeler.md`)

- **Manifest** `services/<ad>/mshub.yaml` — yazan: öğe; okuyan: hub (`/src`, salt-okur), CLI (hub API'si üzerinden).
- **Worker sözleşmesi** — hub → model öğesi: `GET /healthz`, `POST /api/infer` (multipart → zip).
- **Hub API'si** — CLI → hub: `http://127.0.0.1:${MSHUB_HUB_PORT}` (`/healthz`, `/api/*`).
- **İş sonuçları** `MSHUB_JOBS_HOST_DIR` → `/app/jobs` — yazan: yalnız hub.
- **HF hub cache** `MSHUB_MOUNT_HF_CACHE` — yazan: kullanıcı (`hf download`); hub ve öğeler salt-okur. HF home (token) asla bağlanmaz.
- **Docker** — ağ `${MSHUB_NETWORK}`, konteyner `mshub-<ad>`, etiketler `io.mshub.*`.

## Tüm platformu çalıştırma

```bash
cp .env.example .env            # sonra host yollarını düzenle
make build                      # hub'ı kaynaktan derle + ayağa kaldır (override aktif)
make ps && make logs
curl 127.0.0.1:7700/healthz
```

Compose **varsayılan taşımaz**: her değişken `${VAR:?...}`, eksik ya da boş değer komutu
durdurur. Yalnız `MSHUB_MOUNT_COMFYUI_*` boş kalabilir (`${VAR?...}`; satır yine durur): o
zaman `comfyui` "açılamaz" görünür, gerisi çalışır. `.env.example` eksiksiz
anahtar listesidir; değişken eklerken onu da güncelle.
Hub Docker soketini tutar; portu yalnız `127.0.0.1`'e yayınlanır, başka yere açılmaz.

## Bileşen başı geliştirme

```bash
make test                     # hub + echo + CLI birim testleri
make test-integration         # hub'ı gerçek Docker'a karşı dener (echo kopyaları; Docker + mshub ağı gerekir)
make validate-manifests       # services/*/mshub.yaml → hub'ın manifest modeli
make schema                   # manifest modeli değişince: mshub-docs/semalar/manifest.schema.json
cd mshub-hub && uv sync && uv run pytest
cd services/echo && uv sync && uv run pytest
cd mshub-cli && uv sync && uv run pytest     # taklit hub'a (httpx2 MockTransport) karşı
uv tool install --editable ./mshub-cli       # host'taki mshub komutu; MSHUB_URL kullanıcı env'i
make install-skill                           # mshub-cli/skill/SKILL.md → ~/.claude/skills/mshub (agent'lar için)
```

Manifest biçimi değişirse: model (`mshub-hub/src/mshub_hub/manifest.py`) + `make schema` +
etkilenen manifestler + 03 §1 aynı commit'te.

## Düzenleme notları

- Tek git reposu: bileşen dizinlerinde `git init` yapılmaz; deneme projeleri bu dizinin
  dışında açılır. Geçici dosyalar `.tmp/<iş>/` altında (gitignore'da), iş sonunda silinir.
- Geriye uyumluluk yok: bir uç, alan, env ya da yol değişince eskisi aynı commit'te kalkar.
- Model kütüphanelerinin API'leri kod yazmadan önce güncel belgelerden denetlenir.
- GPU: RTX 50 serisi (`sm_120`) CUDA ≥ 12.8 PyTorch ister (`mshub-docs/06-ortam.md`). Mutlak
  host yolu ve kişisel bilgi repoya yazılmaz; yalnız `.env`'de durur.
