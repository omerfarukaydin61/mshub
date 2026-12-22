# Kavramlar

## Çekirdek kavramlar

### Öğe (entry)

Hub'ın çalıştırabildiği her şey: bir model ya da bir uygulama. Bir **ad**la tanınır
(`[a-z][a-z0-9-]*`, ör. `sam3`); ad katalogda tektir. `hub` adı ayrılmıştır.

- **Üreten:** içinde `mshub.yaml` olan bir bileşen dizini `services/<ad>/`.
- **Tüketen:** hub (katalog, yaşam döngüsü), CLI (yardım, argüman ayrıştırma).
- **Yaşam döngüsü (öğe durumu):**

```
absent ──build──▶ built ──start──▶ starting ──healthz 200──▶ ready ⇄ busy
   ▲                ▲                  │                       │
   │                └──── stopping ◀───┴── boşta süresi / stop / tahliye
   └── imaj silindi                    └──▶ error (başlamadı, çöktü)
```

| Durum | Anlamı |
|---|---|
| `absent` | manifest var, imaj derlenmemiş |
| `built` | imaj var, konteyner yok |
| `starting` | konteyner oluşturuldu, sağlık yoklaması henüz 200 değil (model yükleniyor) |
| `ready` | sağlıklı, çalışan iş yok |
| `busy` | üzerinde bir iş çalışıyor (asla tahliye edilmez, toplanmaz) |
| `stopping` | durdurma istendi, konteyner kaldırılıyor |
| `error` | konteyner kapandı ya da hiç sağlıklı olmadı; son log satırları `mshub ps` için tutulur |
| `invalid` | manifest geçersiz; katalogda hatasıyla görünür, başlatılamaz |

- **Erişilebilirlik (availability):** durumdan ayrı olarak hub her öğe için düz bir
  `run` / `start` çağrısının şu an ne yapacağını söyler
  ([kararlar/0011](kararlar/0011-durum-hub-hesaplar.md)):
  `ready` (hemen işler) · `startable` (soğuk başlar; gerekçe ör. hangi boştaki model
  tahliye edilecek) · `blocked` (kabul hatasıyla döner; gerekçe: ağırlık, bağlama, VRAM,
  son açılış hatası ya da geçersiz manifest). CLI bunu yeşil / turuncu / kırmızı noktayla
  gösterir.

### Model (öğe türü `model`)

Worker sözleşmesi üzerinden **iş** sunan öğe: parametreler ve dosyalar girer, çıktıların
zip'i çıkar. Boşta kalma süresi vardır, boştayken tahliye edilebilir. Örnekler: `sam3`,
`hunyuan3d`, `echo`.

### Uygulama (öğe türü `app`)

Kullanıcının tarayıcıda açtığı bir **web arayüzü** sunan öğe. Hub yalnız başlatır,
sağlığını yoklar ve durdurur; işi yoktur. Boşta kalma süresi varsayılan olarak `never`.
Kullanıcı `--evict` vermedikçe tahliye edilmez. Örnek: `comfyui`.

### Manifest

Bir öğenin `mshub.yaml` dosyası: ad, tür, sürüm, yardım metinleri, GPU ve VRAM tahmini,
portlar, bağlamalar, env, ağırlıklar, parametreler, çıktılar, örnekler. Bir öğenin nasıl
çalıştığının **tek** tarifi; hub ve CLI her şeyi ondan türetir. Biçim:
[03-sozlesmeler.md](03-sozlesmeler.md#1-manifest-mshubyaml).

### Worker

Model öğesinin konteynerinde worker sözleşmesini (`GET /healthz`, `POST /api/infer`)
gerçekleyen süreç. Modeli açılışta bir kez yükler, sonra işleri tek tek sunar.

### İş (job)

Bir modelde tek bir çıkarım isteği.

- **Alanlar:** `id` (ULID), `entry`, `params` (JSON), girdi dosya adları, `state`,
  `message` (insan okur ilerleme), `created_at`, `started_at`, `finished_at`, `error`.
- **Üreten:** CLI (`POST /api/jobs`). **Yürüten:** hub → worker.
- **Yaşam döngüsü:** `queued → building → starting → running → done | error | cancelled`
  (öğe zaten ayaktaysa `building` ve `starting` atlanır).
- **Sonuç:** hub'ın sakladığı bir zip; `MSHUB_JOB_RETENTION` sonra silinir.

### Parametre (param)

Bir modelin manifestte tanımlı tek girdisi: `name`, `type`, `required`, `default`, `help`,
isteğe bağlı `choices`. CLI'da `--<name>` bayrağı olur. Tipler: `file`, `string`, `int`,
`float`, `bool`, `enum`, `floats` (sayı listesi, ör. kutu `x1,y1,x2,y2`; CLI'da virgülle ya
da boşlukla ayrı), `json`. `file` parametreleri yüklenir; diğerleri params JSON'unda gider.

### Bağlama (mount)

Bir öğenin ihtiyaç duyduğu, manifestte **simgesel adla** (`hf_cache`, `comfyui_src`, …)
konteyner hedefi ve kipiyle tanımlanan host kaynağı. Hub adı
`MSHUB_MOUNT_<AD>` (büyük harf) env'inden host yoluna çözer; bu yüzden manifestlerde
host yolu bulunmaz. Bağlama, host yolu yerine **adlandırılmış Docker volume**'u
(`volume:`) da olabilir.

### VRAM bütçesi

`MSHUB_VRAM_BUDGET_GB`: hub'ın dağıtabileceği GPU belleği. GPU'lu her öğe `vram_gb`
bildirir (öğe başına bir kez ölçülmüş tahmin). Çalışan öğelerin toplamı bütçeyi asla
aşmaz.

### Boşta kalma süresi (idle timeout)

Bir modelin son işi bittikten sonra ne kadar ayakta kalacağı. Manifestten gelir; çağrı
başına `--keep <süre>` ile ezilir (öğe durana kadar geçerli). Süreler: `90s`, `10m`, `2h`,
`never`.

### Tahliye (eviction)

Başka bir öğeye VRAM açmak için boştaki (`ready`) bir öğeyi durdurmak; en uzun süredir
kullanılmayan önce. Meşgul öğeler asla tahliye edilmez; uygulamalar yalnız `--evict` ile.

### Ağırlıklar

Bir öğenin ihtiyaç duyduğu model dosyaları; Hugging Face repo kimlikleri olarak (isteğe
bağlı `allow_patterns` ile) tanımlanır. HF cache'te repo için boş olmayan bir snapshot
varsa **mevcut** sayılır.

## Terimler

| Terim | Anlamı |
|---|---|
| hub | `mshub-hub` servisi |
| katalog | hub'ın manifestlerden bulduğu öğelerin kümesi |
| soğuk başlangıç | önce öğeyi başlatması (belki derlemesi) gereken çağrı |
| sıcak çağrı | zaten `ready` olan bir öğede çağrı |
| sahiplenme (adopt) | hub'ın yeniden başladıktan sonra zaten çalışan bir mshub konteynerinin yönetimini devralması |
| HF cache | Hugging Face hub cache dizini (`…/huggingface/hub`) |
| host yolu | Windows host'taki bir yol; Docker Desktop'un bind-mount için kabul ettiği biçimde |
