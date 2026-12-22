# Yol haritası

**Akış:**
- Her faz sonunda durulur, bitti kriteri doğrulanır, "Sonuç" yazılır. Kullanıcı onay
  verince sonraki faza geçilir.
- İş yalnız buradaki görevlerden yapılır. Sonradan giren işler etiketlenir:
  **Eklendi (kullanıcı isteği, karar)** ya da **Önerildi, kullanıcı kararı bekleniyor**.
- Faz durumu burada ve [DURUM.md](DURUM.md)'de işaretlenir.

**Durum işaretleri:** ⬜ başlamadı · 🟨 sürüyor · ✅ bitti

| Faz | Konu | Durum |
|---|---|---|
| 0 | Kararlar ve iskelet | ✅ |
| 1 | Sözleşmeler + echo öğesi | ✅ |
| 2 | Hub | ✅ |
| 3 | CLI + yürüyen iskelet | ✅ |
| 4 | sam3 öğesi | ✅ |
| 5 | comfyui öğesi | ✅ |
| 6 | hunyuan3d öğesi | ✅ |
| 7 | Durum göstergesi + agent skill'i | ✅ |
| 8 | sam3d öğesi (SAM 3D Objects) | 🟨 |
| 9 | İngilizce repo, Türkçe seçeneği | ✅ |

Bekleyen işler fazların dışında, sondaki [havuzda](#bekleyen-işler-havuz) durur.

---

## Faz 0 — Kararlar ve iskelet

**Amaç:** belgeler onaylı, şemsiye repo yerinde. Platformun iki riskli varsayımı
kanıtlanmış: konteynerde GPU, ve Docker API'si üzerinden host yolu bind-mount'u.

**Görevler**
- [x] 00–06 ve kararlar 0001–0008 kullanıcıya sunuldu ve onaylandı.
- [x] Şemsiye:
      - `docker-compose.yml` (yalnız hub) ve `docker-compose.override.yml` (build);
      - `versions.env`, `.env.example`, `.env` (gitignore'da);
      - `Makefile`, `CLAUDE.md`, `README.md`;
      - `.gitignore` (`.tmp/`, `volumes/` dahil);
      - `git init -b main`.
- [x] Bileşen kabukları: `mshub-hub`, `mshub-cli`, `services/echo`, `services/sam3`,
      `services/hunyuan3d`, `services/comfyui`. Her birinde README (rol, env tablosu),
      `.gitignore` ve `.dockerignore` (CLI'da `.dockerignore` yok).
- [x] Spike A — GPU: `docker run --rm --gpus all <sabitlenmiş CUDA 12.8+ PyTorch imajı>
      python -c "import torch; print(torch.cuda.get_device_name(0), torch.cuda.get_arch_list())"`
      RTX 5070 Ti'yi ve `sm_120`'yi basar. İmaj etiketi [06-ortam.md](06-ortam.md)'de sabitlenir.
- [x] Spike B — konteynerden Docker API'si:
      - `/var/run/docker.sock` bağlı, atılacak bir Python konteyneri, `--gpus all` ve HF hub
        cache'in host yolu olarak verilmiş bind-mount'uyla bir konteyner oluşturur;
      - çocuk konteyner `/hf/hub`'ı listeler;
      - kabul edilen host yolu biçimi [06-ortam.md](06-ortam.md)'ye yazılır, ve
        [03-sozlesmeler.md](03-sozlesmeler.md#7-ortam-değişkenleri)'deki (?) kaldırılır.
- [x] **Eklendi (Faz 2'den öne alındı; bitti kriteri `check_component` HATA'sız ister):**
      `mshub-hub` asgari iskeleti — `uv` projesi, `GET /healthz`, test, Dockerfile;
      `make build` ile compose'dan ayağa kalkar.
- [x] `check_env_contract` ve `docker compose config -q` temiz.
- [x] **Kullanıcı:** git remote kararı → şimdilik remote yok (kullanıcı kararı, 2026-12-21).

**Bitti sayılma kriteri**
- README'deki karar tablosunda 0001–0008 "kabul edildi".
- `docker compose --env-file versions.env --env-file .env config -q` 0 ile çıkar.
- `check_component` HATA vermez (bileşen dizinlerinde iç içe `.git` yok). Kalan
  UYARI'ların gerekçesi Sonuç'ta yazılı.
- Spike A ve Spike B çıktıları Sonuç'a yazılmış; oluşturdukları imaj ve konteynerler
  kaldırılmış.

**Sonuç (2026-12-21):**
- Belgeler onaylandı; kullanıcının isteğiyle belgeler Türkçe şablon biçimine geçti, şemsiye
  ev dizinine taşındı ve öğeler `services/<ad>/` altına alındı. Kararlar 0001–0008 kabul edildi.
- Şemsiye `scaffold.py` ile üretildi, sözleşmelere göre düzeltildi:
  - tek `MSHUB_HUB_PORT`, yalnız `127.0.0.1`;
  - hub'da soket, `/src:ro`, `/hf/hub:ro`, `/app/jobs`;
  - `mshub` ağı, `container_name: mshub-hub`.
- Öğe ve CLI kabukları elle açıldı (compose servisi değiller — kararlar/0003, 0007).
  `git init -b main` yapıldı; commit yok.
- Hub iskeleti: `uv run pytest` 1 test yeşil, `ruff` temiz. `make build` →
  `curl 127.0.0.1:7700/healthz` → `{"status":"ok","version":"0.1.0"}`; port yalnız
  `127.0.0.1:7700`; konteynerde soket, `/src`, `/hf/hub` görünüyor.
- Spike A: `pytorch/pytorch:2.16.0-cuda13.2-cudnn9-runtime` → `torch 2.16.0+cu132`,
  RTX 5070 Ti `(12, 0)`, `sm_120` listede, GPU matmul tamam. Sürücünün CUDA tavanı 13.3.
- Spike B: konteyner içinden docker SDK ile GPU'lu + HF hub cache bind'lı konteyner
  oluşturuldu. `C:/…`, `C:\…` ve `/run/desktop/mnt/host/c/…` biçimlerinin üçü de çalıştı;
  çocuk konteyner GPU'yu ve cache'teki 8 girdiyi gördü.
- Denetimler:
  - `check_env_contract` temiz; `docker compose config -q` 0; `check_docs` 0 hata, 0 uyarı.
  - `check_component`: 0 HATA, 1 UYARI — "CI işi yok". Gerekçe: henüz remote ve registry
    yok (`ci: none`). Remote açılınca CI işi eklenir.
- Kalıntı temizliği:
  - spike konteynerleri `--rm` ile kalktı, `python:3.12-slim` imajı silindi (~130 MB);
  - PyTorch taban imajı bilerek tutuldu: öğelerin sabit GPU tabanı.
- Remote: şimdilik yok (kullanıcı kararı); CI işi remote açılınca eklenir. İlk commit `v0.0.1`.

---

## Faz 1 — Sözleşmeler + echo öğesi

**Amaç:** manifest biçimi çalıştırılabilir hale gelir (doğrulanır, şeması aktarılır) ve
bir öğe worker sözleşmesini gerçekler; hub gerçek bir şeye karşı yazılabilir.

**Görevler**
- [x] `mshub-hub`'da manifest pydantic modeli (`mshub_hub/manifest.py`), süre ve
      parametre tipi ayrıştırma. Geçerli ve geçersiz manifestler için birim testleri (mshub-hub).
- [x] `make schema` modelden `mshub-docs/schemas/manifest.schema.json`'u üretir;
      [03-sozlesmeler.md](03-sozlesmeler.md) ona bağlantı verir (mshub-hub, mshub-docs).
- [x] `echo` öğesi (services/echo):
      - `mshub.yaml` (CPU, `vram_gb: 0`);
      - FastAPI worker: `/healthz` (env'den sahte yükleme gecikmesi) ve `/api/infer`
        (parametreleri ve girdi dosyalarını zip'te döner; yavaş ve başarısız işi taklit
        için `sleep`, `fail` parametreleri);
      - Dockerfile, pytest.
- [x] `sam3`, `hunyuan3d`, `comfyui` manifest taslakları: yalnız yardım metinleri ve
      parametreler, modelle doğrulanmış; fazlarına kadar değerler (?) işaretli (öğeler).

**Bitti sayılma kriteri**
- `mshub-hub` (manifest testleri) ve `services/echo`'da `uv run pytest` yeşil.
- `docker build -t mshub-echo:dev services/echo` başarılı.
- `docker run --rm -p 127.0.0.1:18000:8000 mshub-echo:dev` ile:
  - `/healthz` önce 503, sonra 200 döner;
  - `curl -F params='{"msg":"hi"}' -F file=@x.txt …/api/infer`, `result.json` ve `files/x.txt`
    içeren bir zip döner.
- Dört manifest de doğrulanır.

**Sonuç (2026-12-21):**
- Manifest modeli `mshub-hub/src/mshub_hub/manifest.py`:
  - alan kuralları ve çapraz denetimler (03 §1'e yazıldı);
  - `load_manifest` (ad = dizin adı), doğrulayıcı `python -m mshub_hub.manifest`.
  - `uv run pytest`: 38 test yeşil (hub, sağlık testi dahil); `ruff` temiz.
- `make schema` → [../schemas/manifest.schema.json](../schemas/manifest.schema.json) (19 alan, 6 alt model).
  `make validate-manifests` → `comfyui`, `echo`, `hunyuan3d`, `sam3` dördü de OK.
- `services/echo`: FastAPI worker + manifest + Dockerfile (root dışı `worker` kullanıcısı).
  - `uv run pytest`: 11 test yeşil, 3 MB'lık dosya yüklemesi dahil.
  - Öğrenilen: Starlette `request.form()` varsayılan `max_part_size` 1 MB; echo 1 GB'a
    çıkarır, kural 03 §2'ye yazıldı.
- Docker doğrulaması (`mshub-echo:dev`, `MSHUB_ECHO_LOAD_DELAY=3s`):
  - `/healthz` 503 → ~4. sn'de 200;
  - `/api/infer` → `application/zip`, içinde `result.json` + `files/x.txt`;
  - `fail=true` → 500 `{"error": "istenen hata (fail=true)"}`;
  - konteyner `uid=999(worker)`.
- Temizlik: konteyner `--rm` ile kalktı, `mshub-echo:dev` imajı ve `.tmp/` silindi.
- Taslak manifestlerdeki (?) değerler (repo kimlikleri, VRAM, Hunyuan parametreleri) kendi
  fazlarında doğrulanır.
- Faz 1 commit'i `v0.0.2`; kullanıcı Faz 2'yi onayladı (2026-12-21).

---

## Faz 2 — Hub

**Amaç:** hub, manifeste uyan her öğe için bütün yaşam döngüsünü yürütür; `echo` ile
doğrulanmış.

**Görevler**
- [x] Config modülü: [03-sozlesmeler.md §7](03-sozlesmeler.md#7-ortam-değişkenleri)'deki her env;
      eksikse hemen hata (mshub-hub).
- [x] Katalog:
      - `/src/services/*/mshub.yaml` keşfi, değişince (mtime) yeniden yükleme;
      - `/hf/hub`'a karşı ağırlık varlık denetimi;
      - Docker API'siyle imaj varlığı.
- [x] Derleyici: `/src/services/<ad>`'dan iş olarak derleme, log iş mesajına akar;
      `--clean` öğenin adlandırılmış volume'larını siler.
- [x] Yaşam döngüsü:
      - etiketler, ağ, bağlamalar (`MSHUB_MOUNT_*`'tan çözülür), env, GPU isteği ve
        uygulamalarda yayınlanan arayüz portuyla oluşturma;
      - `startup_timeout` içinde sağlık bekleme;
      - durdurma/kaldırma;
      - hub açılışında etiketli konteynerleri sahiplenme.
- [x] GPU hakemi: çalışan öğelerin `vram_gb`'sinden defter; `ready` modelleri LRU
      tahliye; yetmezse tutanlarla `vram_busy`; `evict` ve `wait` seçenekleri.
- [x] İşler:
      - öğe başına FIFO kuyruk (öğe başına tek çalışan iş);
      - worker'a iletme, zip'i `/app/jobs`'ta saklama;
      - saklama süresi temizleyicisi, iptal.
- [x] Boşta toplayıcı; `--keep` ezmesi hub belleğinde ve bir etikette tutulur.
- [x] [03-sozlesmeler.md §4](03-sozlesmeler.md#4-hub-http-apisi-cli--hub)'teki API uçları.
- [x] Testler:
      - sahte Docker katmanıyla birim testleri;
      - `echo` ile gerçek Docker'a karşı entegrasyon testleri (işaretli,
        `make test-integration` ile koşar).

**Bitti sayılma kriteri**
- `make up` → `curl 127.0.0.1:$MSHUB_HUB_PORT/healthz` 200.
- Entegrasyon test takımı yeşil; şu durumları kapsar:
  - soğuk iş (derle → başlat → sonuç) ve sıcak iş;
  - başarısız iş (`fail=true` → iş `error`, konteyner `ready` kalır);
  - kısa süre sonra boşta durdurma;
  - tahliye: test bütçesinin üstünde `vram_gb` taşıyan iki echo benzeri öğe;
  - meşgulken `vram_busy`;
  - hub yeniden başlayınca çalışan öğeyi sahiplenir;
  - saklama süresi eski sonuçları siler.
- Hub üzerinden sıcak `echo` işinin gidiş-dönüşü < 1 sn (ölçülmüş, Sonuç'a yazılmış).

**Sonuç (2026-12-21):**
- Hub modülleri (`mshub-hub/src/mshub_hub/`): `config`, `catalog`, `docker_backend`,
  `supervisor` (yaşam döngüsü + GPU hakemi + toplayıcı + sahiplenme), `jobs`, `params`, `app`.
- **Plandan sapma — derleme yolu:** docker SDK'nın derleyicisi BuildKit'in
  `RUN --mount=type=cache`'ini desteklemiyor (echo dahil bütün öğe Dockerfile'ları
  kullanıyor). Hub imajına `docker:29.5.2-cli`'dan docker CLI + buildx kopyalandı; derleme
  `docker build` ile, geri kalan her şey SDK ile. Sürüm pini [06-ortam.md](06-ortam.md)'de.
- **Sözleşme netleşmeleri (03 §4, §6, §2):**
  - hata nesnesine `code` eklendi; kodlar ve CLI çıkış kodu eşlemesi tabloya yazıldı;
  - `ps` cevabı `{"entries": […], vram_used_gb, vram_budget_gb}`;
  - öğe imajlarına `REGISTRY` öneki gelmez (hub yerelde derler); başarılı derlemeden
    sonra öğenin eski imajları silinir;
  - hub, dosya yoksa da worker'a multipart gönderir: httpx2 yalnız form alanıyla
    `x-www-form-urlencoded` yollar, bu yüzden `params` dosya adı olmayan bir parçadır.
- Ağırlık denetimi derlemeden önce yapılır (01'deki sıra değişti): ağırlığı olmayan öğe
  boşuna derlenmez.
- `--keep`: konteyner oluşturulurken `io.mshub.idle_timeout` etiketine yazılır. Çalışan
  öğeye sonradan verilen `--keep` yalnız bellekte durur (etiketler değiştirilemez);
  hub yeniden başlarsa oluşturma anındaki değer geri gelir.
- `MSHUB_SRC_HOST_DIR` artık hub'a env olarak verilmiyor (yalnız `/src` bağlaması için
  compose kullanır); derleme bağlamı hub'ın `/src`'sinden gönderilir.
- Testler:
  - `uv run pytest`: 75 birim testi yeşil (sahte Docker katmanı + httpx2 `MockTransport`
    worker'ları); `ruff` temiz.
  - `make test-integration`: 7 entegrasyon testi yeşil (38,7 sn). Kapsanan durumlar:
    soğuk ve sıcak iş, başarısız iş, boşta durdurma (`--keep 2s`), iki 10 GB'lık öğeyle
    LRU tahliye (bütçe 15 GB), meşgulken `vram_busy` ve `--wait` ile bekleme, hub yeniden
    başlayınca aynı konteyneri sahiplenme, saklama süresi temizliği.
- Canlı hub (`make build`):
  - `curl 127.0.0.1:7700/healthz` 200; port yalnız `127.0.0.1:7700`;
  - konteynerde docker CLI 29.5.2 = motor 29.5.2;
  - host'tan echo işi: soğuk 5,3 sn (derleme dahil); **sıcak gidiş-dönüş 61–74 ms**
    (10 iş; gönder + 10 ms yoklama + zip indir). Test konteynerinin içinden: 9–11 ms;
  - `docker restart mshub-hub` → echo aynı konteyner kimliğiyle `ready`, boşta süresi
    etiketten geldi;
  - sam3 işi → `weights_missing`, ipucu `hf download facebook/sam3`;
  - echo boşta süresi (2m) dolunca toplayıcı onu durdurdu.
- Kalıntılar: `itest-*` konteynerleri ve imajları test sonunda, `mshub-hub:test`
  `make test-integration` sonunda silindi.
- Faz 2 commit'i `v0.0.3`; kullanıcı Faz 3'ü onayladı (2026-12-21).

---

## Faz 3 — CLI + yürüyen iskelet

**Amaç:** `mshub`, host'taki her klasörden hub'a karşı çalışır; `echo` ile uçtan uca.

**Görevler**
- [x] `mshub-cli` paketi (`uv`, giriş noktası `mshub`):
      [03-sozlesmeler.md §5](03-sozlesmeler.md#5-cli-yüzü-kullanıcı--cli)'teki komutlar;
      manifestten dinamik bayraklar.
- [x] Çıktı açma kuralları (üzerine yazmama), çıkış kodları, `--json`.
- [x] `mshub docs` kataloğu tek markdown yardım belgesi olarak üretir.
- [x] Kurulum: `uv tool install --editable ./mshub-cli`; `MSHUB_URL` kullanıcı env'i olarak.
- [x] Testler: taklit hub'a (httpx2 `MockTransport`) karşı pytest; argüman kurma, hatalar,
      açma kuralları.

**Bitti sayılma kriteri**
- Yeni bir PowerShell penceresinde, `%USERPROFILE%\Pictures` içinde:
  - `mshub ls`, `mshub info echo` ve `mshub run echo --help` çalışır;
  - `mshub run echo --msg hi --file .\bir.jpg` sonucu o klasöre yazar;
  - `mshub ps`, `echo`'yu kalan boşta süresiyle gösterir;
  - süre dolunca `mshub ps` boştur.
- Hub durdurulmuşken `mshub ls` 3 ile çıkar ve nasıl başlatılacağını söyler.

**Sonuç:** (2026-12-21) Bitti kriterlerinin hepsi sağlandı.
- `mshub-cli` (httpx2 + rich, argümanlar stdlib `argparse`):
  - 03 §5'teki bütün komutlar;
  - `run` bayrakları öğenin manifestinden kurulur; `info`, `run <ad> --help` ve `docs`
    aynı markdown üreticisini kullanır;
  - argparse'ın kendi metinleri Türkçeye çevrildi (Faz 9'da kalktı).
- 03 §5 netleşti ve genişledi:
  - üzerine yazmama kuralı: zip'teki *herhangi* bir yol varsa alt klasör; kısa kimlik =
    iş kimliğinin son 8 karakteri;
  - CLI sonucu indirince işi hub'dan siler;
  - Ctrl+C kuyruktaki işi iptal eder; çıkış `130`;
  - `bool` → `--x/--no-x`; `floats` → virgülle ya da boşlukla ayrı (PowerShell
    `10,20,30,40`'ı tek argüman geçirir, ikisi de kabul edilir); `json` → `@dosya.json`;
  - `start` ve `open` `--keep/--evict/--wait` alır (hub API'si zaten destekliyordu);
  - `--json` biçimi: `{job, out, files}`;
  - `MSHUB_URL`'in varsayılanı yok.
- `mshub logs -f` için hub'a `GET …/logs?follow=true` eklendi (konteyner durana kadar
  akış); 03 §4 güncellendi. Hub testleri 76.
- `open` / `start`: imaj yoksa CLI önce derleme işini ilerlemesiyle gösterir; ağırlık
  eksikse derlemeyi atlar (hub zaten derlemeden reddeder).
- Testler: CLI 31 birim testi (taklit hub: katalog, run multipart'ı ve tip dönüşümleri,
  üzerine yazmama, zip güvenliği, hata → çıkış kodu, Ctrl+C, open/build/ps/logs/docs);
  hub 76; `ruff` temiz.
- Canlı doğrulama (yeni bir `powershell.exe`, `MSHUB_URL` kayıt defterinden okundu,
  bulunulan klasör `%USERPROFILE%\Pictures`):
  - `mshub ls`, `mshub info echo`, `mshub run echo --help` 0 ile çıktı;
  - `mshub run echo --msg hi --file .\bir.jpg` → `result.json` ve `files\bir.jpg`
    o klasörde (3,1 sn); ikinci çalıştırma `echo-tq8dkxsc\` altına yazdı;
  - `mshub ps` → `echo ready 1m 59s`; boşta süresi (2m) dolunca `no running entries`;
  - `mshub logs echo -f` yeni işin log satırını canlı gösterdi;
  - `docker stop mshub-hub` → `mshub ls` 3 ile çıktı, ipucu `make up`.
- Kalıntılar: `Pictures`'taki deneme dosyaları silindi; klasör eski haline döndü.
- Bilinçli sınır: rich, yönlendirilmiş çıktıda tabloları 80 sütuna sarar; script'ler için
  `--json` vardır (yalnız `run`'da; `ls`/`ps` için gerekirse sonra eklenir).
- Faz 3 commit'i `v0.0.4`; kullanıcı Faz 4'ü onayladı (2026-12-21).

---

## Faz 4 — sam3 öğesi

**Amaç:** `mshub run sam3` ile metin ya da örnek kutu istemiyle görüntü segmentasyonu
([kararlar/0009](kararlar/0009-sam3-1-goruntu-yolu.md)).

**Görevler**
- [x] Ağırlık: kullanıcının cache'inde `facebook/sam3.1` var; repo kimliği ve
      `sam3.1_multiplex.pt` doğrulandı.
- [x] Kütüphane seçimi: resmi `sam3` paketi (Transformers entegrasyonu yok); görüntü yolu,
      nokta istemi ve torch sürümü denendi → karar 0009 (kullanıcı onayladı).
- [x] `services/sam3` worker'ı:
      - `uv` projesi: torch 2.10.0 cu128 index'ten, `sam3` commit'e sabitli; ağır
        bağımlılıklar yalnız Linux'ta (host'ta birim testleri koşsun diye);
      - model arka planda yüklenir, `/healthz` o sırada 503; checkpoint anahtar uyumu
        denetlenir (yalnız `convs.3` eksik olabilir);
      - istemler `--prompt`, `--box`, `--exclude`, `--threshold`; EXIF yönü uygulanır;
      - çıktılar `result.json`, `masks/<i>.png`, `overlay.png`.
- [x] Manifest: `weights` → `facebook/sam3.1` (`allow_patterns`), parametreler ve örnekler
      karar 0009'a göre; `vram_gb` ölçülür.
- [x] Testler: taklit segmentleyiciyle birim testleri (istek doğrulama, zip, maskeler,
      bindirme); `make test`'e eklenir.
- [x] Canlı ölçüm: soğuk başlangıç, sıcak çağrıda mshub'ın eklediği süre, boşta kalma
      sonrası VRAM (`nvidia-smi`).

**Bitti sayılma kriteri**
- [00-amac-ve-kapsam.md](00-amac-ve-kapsam.md#başarı-ölçütleri)'deki sam3 başarı
  ölçütleri ölçülmüş olarak sağlanır.

**Sonuç:** (2026-12-21) Bitti kriterlerinin hepsi sağlandı.
- Ağırlık ve yol: kullanıcının cache'indeki `facebook/sam3.1`, resmi `sam3` paketinin
  görüntü modeliyle ([kararlar/0009](kararlar/0009-sam3-1-goruntu-yolu.md)).
  - Denenip bırakılanlar: nokta istemi (3.1'in izleyici ağırlıkları uymuyor), resmi 3.1
    video tahmincisi (bu commit'te kırık), ortak torch 2.16 tabanı (`torch.jit.script` yok).
  - Kullanıcı seçti: noktasız; istemler `--prompt`, `--box`, `--exclude`, `--threshold`.
- `services/sam3`:
  - `uv` projesi; torch 2.10.0+cu128 ve `sam3@8a0d491` yalnız Linux'ta, host'ta yalnız
    sözleşme katmanı;
  - `setuptools<82` (sam3 `pkg_resources` kullanıyor; 82'de kaldırıldı);
  - iki aşamalı Dockerfile (git yalnız derlemede); imaj 12,1 GB; hub ile derleme 7 dk 56 sn.
- Worker: model arka planda yüklenir (`/healthz` 503). Checkpoint anahtarları denetlenir:
  1166 tensör yüklendi, 36'sı kullanılmadı, izinli 4 eksik (`convs.3`).
  - bf16 autocast; EXIF yönü uygulanır;
  - örnekler skora göre azalan; `result.json` + `masks/<id>.png` + `overlay.png`
    (maske, kutu, `id skor` etiketi).
- Testler: sam3 19 birim testi (taklit segmentleyici); `make test`'e eklendi.
- Canlı ölçüm (yeni `powershell.exe`, `%USERPROFILE%\Pictures`):
  - soğuk `mshub run sam3 --image … --prompt wheel` → 4 tekerlek (0,95–0,88): 52 sn ilk,
    39 sn ikinci (model yükleme 34,6 sn; 3,5 GB checkpoint Windows bind mount'tan);
  - sıcak, 800x534: model 180–200 ms, toplam 760–800 ms → **mshub'ın ek yükü
    560–620 ms** (~360'ı CLI sürecinin açılışı);
  - 12 MP görüntü: uçtan uca 1,9–2,4 sn;
  - VRAM: yüklü 3,8 GB, çıkarımda tepe ≈ 5,5 GB (12 MP'de de) → `vram_gb: 6`;
  - `--keep 1m` sonrası toplayıcı durdurdu; VRAM 1659 MiB'e döndü (başlangıç 1660);
  - kutu örneği: bir poşetin kutusu → 4 poşetin hepsi (0,96–0,86);
  - istem yokken çıkış 2 ve Türkçe mesaj.
- Ölçerken bulunan ve düzeltilen:
  - hub: tek öğenin durumu için bütün imajlar listeleniyordu. Docker Desktop'ta
    `images.list` ~300 ms sürüyor; artık `image_exists` (~20 ms) kullanılıyor.
    `GET /api/catalog/<ad>` 310 → 40 ms. Hub 77 test.
  - CLI: iş yoklaması 20 ms'den başlayıp 1,2 katına çıkıyor (sabit 250 ms yerine).
  - CLI: `NUL`'a yönlendirilen `--help` cp1252 hatası veriyordu; ölçüt artık `isatty`
    değil akışın kodlaması. CLI 33 test.
- Kalıntılar: `Pictures`'taki deneme dosyaları silindi.
- Faz 4 commit'i `v0.0.5`; kullanıcı Faz 5'i onayladı (2026-12-21).

---

## Faz 5 — comfyui öğesi

**Amaç:** `mshub open comfyui`, kullanıcının mevcut ComfyUI'sini modelleri ve custom
node'larıyla açar ([kararlar/0008](kararlar/0008-comfyui-mevcut-klasor.md)).

**Görevler**
- [x] Klasör incelendi (2026-12-21):
      - ComfyUI `9d1abc0`, Windows venv'i torch 2.11.0+cu128 / Python 3.12;
      - 5 custom node; `segment-anything-2` ve `controlnet_aux` `torch.jit.script`
        kullanıyor, torch 2.16'da kırılır;
      - iş akışının node tipleri yalnız kurulu paketlerden (core, KJNodes,
        controlnet_aux, segment-anything-2).
- [x] Çalışma ortamı imajı:
      - `python:3.12` + torch 2.11.0/torchvision 0.26.0/torchaudio 2.11.0 cu130 (kullanıcının
        Windows'taki sürümü, CUDA 13 derlemesi; ortak 2.16 tabanı değil; 06'ya yazıldı);
      - sistem paketleri: git (Manager), ffmpeg (VideoHelperSuite), libgl1 +
        libglib2.0-0 (opencv).
- [x] Entrypoint (`mshub-comfyui-venv` volume'unda venv):
      - `--system-site-packages`; torch imajdan, kısıt dosyasıyla sabit;
      - kaynak: bağlı `requirements.txt` ve her `custom_nodes/*/requirements.txt`;
      - **pip** ile kurar: uv, sistem site-packages'ı kurulu saymaz, torch'u yeniden
        indirirdi;
      - yalnız hash değişince yeniden kurar.
- [x] İmajın kendi `extra_model_paths.yaml`'ı: bağlı modeller klasörü (`/models`), ComfyUI'nin
      standart klasör adlarıyla.
- [x] İş akışları klasörü salt-okur bağlanır (`MSHUB_MOUNT_COMFYUI_WORKFLOWS` →
      `user/default/workflows/ComfyUI-workflows`) — kullanıcı istedi (2026-12-21).
- [x] Manifest: sağlık yoklaması, `ui.host_port: 8188`, `startup_timeout`, `vram_gb`.
- [x] Canlı ölçüm:
      - ilk açılış (pip kurulumu dahil) ve sonraki açılışlar;
      - iş akışının node tiplerinin hepsi `/object_info`'da;
      - Windows klasöründe ComfyUI'nin kendi yazdıkları dışında değişiklik olmaması
        (`git status`).

**Bitti sayılma kriteri**
- [00-amac-ve-kapsam.md](00-amac-ve-kapsam.md#başarı-ölçütleri)'deki ComfyUI ölçütü sağlanır.
- Kullanıcının `video_wan2_2_14B_animate.json` iş akışı eksik node tipi olmadan yüklenir.

**Sonuç:** (2026-12-21) Bitti kriterlerinin hepsi sağlandı.
- `services/comfyui`: `Dockerfile`, `requirements-image.txt`, `entrypoint.py`,
  `extra_model_paths.yaml`, manifest, README. İmaj 8,76 GB; içinde ComfyUI kodu yok.
- torch derlemesi: önce cu128 (Windows venv'iyle aynı) denendi, iki sebeple cu130'a geçildi:
  - `controlnet_aux`'un kurduğu onnxruntime-gpu 1.32 CUDA 13 ister; cu128'de
    `libcublasLt.so.13` bulunamadı ve DWPose sessizce CPU'ya düştü. cu130'da CUDA oturumu
    açılıyor (torch önce yüklenince kütüphaneleri ondan bulur);
  - ComfyUI `sm_120`'de CUDA < 13 için "performans çok kötü" uyarısı veriyordu; kalktı.
- Canlı ölçüm (`mshub open comfyui --no-browser`):
  - ilk açılış, venv boş (`mshub build comfyui --clean` sonrası): **172–176 sn**
    (pip kurulumu ~4,7 GB venv);
  - sonraki açılışlar: **17–23 sn**; zaten açıkken `open` 0,4 sn;
  - requirements değişince (cu128 → cu130) yeniden kurulum: 21 sn;
  - `/object_info` 1502 node tipi; `video_wan2_2_14B_animate.json`'un 36 tipinin hiçbiri
    eksik değil; arayüz `200`; bf16 matmul GPU'da çalışıyor;
  - Windows klasörü: `git status` temiz; değişenler yalnız ComfyUI'nin kendi yazdıkları
    (`temp/`, `user/comfyui_8188.log`, `user/__manager/cache/`) ve iş akışları bağının
    boş bağlama noktası `user/default/workflows/ComfyUI-workflows/`;
  - VRAM: boşta ~0,3 GB (CUDA bağlamı). Wan 14B iş akışı koşturulmadı (girdi videosu ve
    dakikalar süren üretim gerekir); `vram_gb: 14` modelin boyutundan.
- Bulunan ve çözülen: değişiklik yokken de `mshub build comfyui` zaman zaman pip katmanını
  yeniden derliyordu (4–8 dk; apt katmanı cache'ten geliyordu). Hub'ın kodu sebep değildi:
  aynı komut hub'da da elle de bazen cache'ten geliyor, bazen gelmiyordu. Sebep Docker
  Desktop'ın derleme cache'i sınırıydı (`builder.gc.defaultKeepStorage: 20GB`): silinebilir
  kısım ~13,7 GB iken her yeni 7,8 GB'lık pip kaydı onu 20 GB'ın üstüne çıkarıyor, GC bir pip
  kaydını silip 19,76 GB'a iniyordu. Motor logu GC'yi yazmadığından doğrudan log kanıtı yok.
  Kullanıcı onayıyla sınır 150 GB'a çıkarıldı (06); Docker Desktop yeniden başladı, aynı
  konteynerler geri geldi; derleme cache'ten 5 sn.
- İlk derleme 21 dk sürdü; çoğu yavaş Debian aynasından apt indirmesi.
- Faz 5 commit'i `v0.0.6`; kullanıcı Faz 6'yı onayladı, kapsam: önce şekil, sonra doku
  denemesi (2026-12-21).

---

## Faz 6 — hunyuan3d öğesi

**Amaç:** `mshub run hunyuan3d --image obj.png` bir GLB mesh döner.

**Görevler**
- [x] **Kullanıcı:** ağırlıklar HF cache'te (2026-12-21): `tencent/Hunyuan3D-2.1` tam (30 dosya,
      14,9 GB; yarım indirme artıkları silindi). `tencent/Hunyuan3D-2` de iniyor.
- [x] Sürüm seçimi: şekil 2.1, doku 2.0, kullanıcı onayladı
      ([kararlar/0010](kararlar/0010-hunyuan3d-sekil-2-1-doku-2-0.md)).
- [x] Kod: `hy3dshape` (2.1, `82920d6`) ve `hy3dgen.texgen` (2.0, `f8db630`) commit'e
      sabitli; ikisi de torch 2.11.0+cu130'da çalışıyor (06).
- [x] Şekil:
      - worker: görüntü → dokusuz GLB; arka plan silme (`rembg`, modeli imajda), adım
        sayısı, octree çözünürlüğü, tohum;
      - sonuç zip'i: `mesh.glb`, `result.json` (süreler, üçgen sayısı), arka planı
        silinmiş girdi;
      - taklit modelle birim testleri (sam3 gibi): 26 test (doku parametresiyle).
- [x] Manifest: iki ağırlık girdisi, ölçülen `vram_gb: 12` ve süreler; README.
- [x] Canlı ölçüm (şekil, 2026-12-22): ilk açılış 100–117 sn (`mshub run` toplamı
      163–185 sn), sıcak ~35 sn, tepe VRAM ~8,7 GB; mesh su geçirmez, Blender 5.2'de açılıp
      görüntülendi. Bulunan ve çözülenler:
      - `pymeshlab` slim tabanda `libGL` vb. bulamıyordu → çalışma aşamasına kütüphaneler;
      - transformers 5.x DINOv2 katman adlarını değiştirmiş, 2.1 checkpoint'i yüklenmiyordu
        → `transformers<5` (4.57.6);
      - gradio'nun `num_chunks=200000`'i tepeyi 13,7 GB'a çıkarıyordu → 20000 (aynı süre,
        aynı mesh, 8,7 GB);
      - rembg'nin arka planda bıraktığı soluk alfa (≤ 8) zemin plakası üretiyordu → silmeden
        sonra tam saydam;
      - ısınmadaki 2 adımlık boş yüzey traceback'i loglara düşüyordu → ısınmada yutulur.
- [x] Doku (2026-12-22):
      - `custom_rasterizer` `sm_120` için derlenir (ayrı aşama, `nvidia/cuda:13.0.2-devel`);
        `differentiable_renderer`'ın C++ modülü derlenmez, upstream de saf Python'u kullanır;
      - `--texture`: şekilden sonra 2.0 delight + paint. 2.0'ın VRAM tasarruf kipi (CPU
        boşaltması) bu kodda çalışmadı; yerine şekil↔doku takası (karar 0010 güncellendi);
      - VRAM ve süre ölçüldü: sığıyor (tepe ~11,2 GB), sıcak dokulu istek ~75 sn.

**Bitti sayılma kriteri**
- Örnek bir görüntüden üretilen şekil GLB'si Blender'da açılır.
- Doku adımı ya çalışır ya da gerekçesi yazılarak havuza taşınır.

**Sonuç:** (2026-12-22) Bitti kriterlerinin ikisi de sağlandı: şekil GLB'si Blender 5.2'de
açıldı; doku adımı çalışıyor.
- `services/hunyuan3d`: worker (`app.py`, `core.py`, `model.py`), dört aşamalı Dockerfile
  (upstream kod, rasterizer derlemesi, bağımlılıklar, çalışma), manifest, README, 26 birim
  testi. İmaj 10,4 GB.
- Canlı ölçüm (octree 256, 50 adım):
  - ilk açılış 100–123 sn; sıcak dokusuz istek ~35 sn; tepe VRAM ~8,7 GB;
  - sıcak dokulu istek ~75 sn (şekil 34, üçgen azaltma ~3, takas ~8–11 + ~6, boyama
    21–24 sn); ilk doku isteği +40 sn; tepe VRAM ~11,2 GB;
  - dokulu mesh 40 bin üçgen, 2048² doku; Blender'da önden ve arkadan doğru boyanmış
    (tabela yazısı, gözler, gaga).
- Bulunan ve çözülenler (şekil adımındakilere ek):
  - diffusers 0.43 boyama modelinin ağırlık klasöründeki `unet/modules.py`'yi
    `trust_remote_code` olmadan çalıştırmıyor → pipeline imajdaki sabitli sınıflardan
    bileşen bileşen kuruluyor; HF cache'ten kod çalışmıyor;
  - 2.0'ın CPU boşaltması iki yerde kırık: modelleri önce GPU'ya yüklüyor (yükleme 288 sn,
    VRAM 15,7 GB) ve pipeline tensörleri doğrudan `cuda`'da açıyor → takas;
  - takasta süreç boşalan RAM'i tutuyordu (RSS 12,8 GB): sayfa önbelleği ve takas alanı
    dolunca açılış 268 sn'ye, takas 37–48 sn'ye çıktı → `malloc_trim` (RSS ~8,6–10 GB;
    açılış 123 sn, takas 8–11 sn);
  - `expandable_segments` boyamanın ayrılmış tepesini 13,7'den 11,5 GB'a indirdi;
  - hub'ın `hf download` ipucu birden çok desende `--include`'u tekrarlamıyordu (hf ikinci
    değeri dosya adı sayar) → düzeltildi, test eklendi.
- Havuza: hub'da çalışan öğeyi derleyince eski imajla devam etmesi; ortak taban imaj fikri.

---

## Faz 7 — Durum göstergesi + agent skill'i

**Eklendi (kullanıcı isteği, 2026-12-22):** `mshub` bir modelin GPU'da hazır mı, alınabilir
mi, alınamaz mı olduğunu renkle göstersin; başka agent'lar mshub'ı bir skill'le bulsun.

**Amaç:** `mshub` yazınca her öğenin şu an çalışıp çalışamayacağı bir bakışta görünür; bu
PC'deki her Claude oturumu bir model işini mshub'la yapar.

**Görevler**
- [x] Hub: katalog yanıtında `availability` (`ready` · `startable` · `blocked` + gerekçe);
      VRAM kararı hakemin tahliye planından, yan etkisiz
      ([kararlar/0011](kararlar/0011-durum-hub-hesaplar.md)); 5 yeni birim testi (hub 83).
- [x] CLI: `ls` tablosunda renkli nokta + gerekçe (ayrı ağırlık sütunu kalktı); çıplak
      `mshub` durum tablosu, VRAM satırı ve komut ipucu; `info` / `docs` aynı etiketi yazar;
      CLI 35 test.
- [x] Skill: `mshub-cli/skill/SKILL.md`; `make install-skill` onu `~/.claude/skills/mshub/`'a
      kopyalar; açık Claude oturumları yeniden başlatmadan görür.
- [x] Belgeler: 00, 02 (erişilebilirlik), 03 §4–5, 06, CLAUDE.md, README'ler; havuz numarasız
      "Bekleyen işler" oldu (faz numaraları kaymasın diye).

**Bitti sayılma kriteri**
- Canlı hub'da üç renk de doğru gerekçeyle görülür (hazır model, kapalı model, ağırlığı ya da
  VRAM'i olmayan öğe).
- Yalnız skill'i okuyan yeni bir agent, model adı verilmeden istenen bir işi mshub'la yapar.

**Sonuç:** (2026-12-22) Bitti kriterlerinin ikisi de sağlandı.
- Canlı hub'da üç renk doğru gerekçeyle görüldü:
  - hiçbir şey açık değilken dört öğe de `startable`;
  - sam3 açıkken sam3 `ready`, hunyuan3d ve comfyui `startable — stops idle sam3`;
  - comfyui açıkken sam3 ve hunyuan3d `blocked — no VRAM; --evict stops
    comfyui`. Düz `mshub start sam3` o an gerçekten `4` ile döndü.
- Skill denemesi: bu oturumun bağlamını görmeyen bir agent'a yalnız skill'in yolu ve "bu
  görüntüdeki penguenin maskesini çıkar" verildi. `mshub` → `mshub info sam3` →
  `mshub run sam3 … --json` yolunu kendisi izledi; çıkış `0`, soğuk ~29 sn, 1 maske.
- Agent'ın bulduğu eksikler aynı fazda giderildi:
  - `--json` yolları göreli ve `\` ayraçlıydı → mutlak, `/` ayraçlı;
  - terminal yokken ilerleme hiç basılmıyordu → durum değişiminde bir satır;
  - skill renge dayanıyordu → etiketlere; `--out`'un açılması, model seçiminde etiketler.
- Skill `~/.claude/skills/mshub/`'a kopyalanınca açık Claude oturumlarının listesine
  yeniden başlatmadan düştü.
- Testler: hub 83, CLI 36 (önceki 78 / 33).

---

## Faz 8 — sam3d öğesi (SAM 3D Objects)

**Eklendi (kullanıcı isteği, 2026-12-22):** Meta'nın SAM 3D Objects modeli (görüntü + maske →
nesnenin 3B'si) denensin. Resmi kurulum 32 GB VRAM ve torch 2.5.1 cu121 istiyor; bu PC'de
16 GB ve `sm_120` var. Faz, sığıp sığmadığını ölçerek bulur.

**Amaç:** `mshub run sam3d --image … --mask …` bir nesnenin 3B'sini (gaussian splat `.ply`,
mümkünse mesh `.glb`) bu PC'de üretir.

**Görevler**
- [ ] **Kullanıcı:** `facebook/sam-3d-objects` erişimi (kapılı) ve
      `hf download facebook/sam-3d-objects --include "checkpoints/*"` (~13 GB).
- [x] Kod: `facebookresearch/sam-3d-objects` `f91db41`'e sabitlendi; torch 2.8.0 cu128,
      kaolin 0.18.0, spconv-cu126; pytorch3d ve gsplat kaynaktan derleniyor; flash-attn ve
      xformers gerekmedi (`sdpa`); dinov2 kodu imajda
      ([kararlar/0012](kararlar/0012-sam3d-objects.md)). İmaj ağ kapalıyken doğrulandı.
- [x] **Eklendi (kullanıcı isteği, 2026-12-22):** repo başka PC'lere kurulabilir.
      - PC'ye özel yollar ve klasör dökümleri belgelerden çıktı; host yolları yalnız `.env`'de.
      - `hunyuan3d` ve `sam3d`'nin CUDA eklentileri yalnız `sm_120` yerine RTX 20–50 için.
      - `.gitattributes`: her PC'de LF.
      - ComfyUI yolları isteğe bağlı: boşsa yalnız `comfyui` açılamaz.
- [ ] VRAM: aşamalar sırayla GPU'ya alınır, bf16 denenir; tepe VRAM 15 GB bütçe içinde ölçülür.
- [ ] `services/sam3d` worker'ı: görüntü + maske (ya da alfa kanallı görüntü) → zip
      (`.ply`, mümkünse `.glb`); manifest, README, birim testleri.
- [ ] Canlı ölçüm: soğuk/sıcak süre, tepe VRAM; sam3 maskesiyle uçtan uca deneme.

**Bitti sayılma kriteri**
- Örnek bir görüntü ve sam3 maskesinden üretilen çıktı bir görüntüleyicide (splat ya da
  Blender'da mesh) açılır; tepe VRAM ve süreler Sonuç'ta.
- Sığmıyorsa: denenen yollar ve ölçülen tepe VRAM Sonuç'a yazılır, iş gerekçesiyle havuza
  döner.

---

## Faz 9 — İngilizce repo, Türkçe seçeneği

**Eklendi (kullanıcı isteği, 2026-12-22):** repo herkese açık oldu; varsayılan dil İngilizce
olsun, Türkçesi de sunulsun. Faz 8 ağırlıkları beklerken yapılır.

**Amaç:** Türkçe bilmeyen biri repoyu okuyup kurabilir; Türkçe okuyan da belgeleri kendi
dilinde bulur.

**Görevler**
- [x] Belgeler: İngilizcesi `mshub-docs/`, Türkçesi `mshub-docs/tr/`
      ([karar 0013](kararlar/0013-varsayilan-dil-ingilizce.md)).
- [x] README'ler: `README.md` İngilizce, `README.tr.md` Türkçe; birbirine bağlantılı.
- [x] Kod yorumları, testler, CLI ve hub mesajları, manifestler, yapılandırma yorumları,
      skill ve `CLAUDE.md` İngilizce.

**Bitti sayılma kriteri**
- Commit mesajları ve Türkçe belgeler dışında repoda Türkçe metin kalmaz (taramayla).
- Testler, `make validate-manifests` ve belge denetimi temiz; iki dildeki bağlantılar sağlam.

**Sonuç:** (2026-12-22) Bitti kriterlerinin ikisi de sağlandı.
- Tarama Türkçe belgeler dışında Türkçe metin bulmuyor; iki dildeki bütün bağlantı ve
  çıpalar sağlam.
- 196 birim testi geçiyor (öncekiyle aynı sayı), 5 manifest geçerli, şema yeniden üretildi.
- Kodda yalnız metin değişti; tek istisna, CLI'ın Türkçe argparse tablosunun kalkması.
- Entegrasyon testleri koşulmadı, imaj yeniden derlenmedi: çalışan hub `make build`'e kadar
  Türkçe mesaj verir.

---

## Bekleyen işler (havuz)

Fazlara girmemiş işler; bitti kriteri yok. Bir iş yapılmadan önce bir faza taşınır.

- SAM 3 video segmentasyonu / takibi.
- `facebook/sam3` ile nokta ve tek nesne kutusu istemi (karar 0009'da 3.1'de yok).
- Yeni öğe adayları (Z-Image-Turbo, Video-Depth-Anything,
  Gemma 4, LTX).
- Hub'ı açan bir MCP sunucusu; Claude öğeleri araç olarak çağırabilsin.
- Hub için küçük web paneli (katalog, ps, loglar).
- Bileşen başı CI işi (`hub/v*` tag'inde imaj yayını).
- Manifest tahminleri yerine ölçülen VRAM (konteyner başına `nvidia-smi` dağılımı).
- Hub çalışmıyorsa CLI'ın onu kendisinin başlatması.
- comfyui'nin `vram_gb: 14` değerini Wan 2.2 Animate iş akışını gerçekten çalıştırarak
  ölçmek (Faz 5'te koşturulmadı; kullanıcı şimdilik kullanmayacak, 2026-12-21).
- Hub: öğe çalışırken `mshub build` yeni imajı derler ama çalışan konteyner eski imajla
  devam eder (Faz 6'da görüldü); kullanıcı `mshub stop` yapmazsa yeni kod devreye girmez.
  Çözüm adayları: derleme sonrası boşta olanı yeniden başlatmak ya da `ps`'te "eski imaj"
  uyarısı.
- Fikir (2026-12-22, kullanıcı: şimdilik fikir olarak kalsın): GPU öğeleri için ortak taban
  imaj (Python + torch + CUDA bir kez); her öğe kendi paketlerini üstüne ekler. Üç GPU imajı
  ~31 GB, çoğu tekrarlanan torch. Önkoşul: sam3'ün torch 2.10 cu128'den 2.11 cu130'a geçmesi.
