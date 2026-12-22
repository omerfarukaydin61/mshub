# mshub-docs

[English](../README.md) · Türkçe

**mshub — model ve servis merkezi** için tek kaynak belge. Bileşen dizinlerinde README
dışında mimari anlatım tutulmaz (rol, çalıştırma, env tablosu, uçlar); hepsi burada.

## Yeni oturumda okuma sırası

1. [DURUM.md](DURUM.md): şu an hangi fazdayız, son ne yapıldı, sıradaki adım ne.
2. [04-yol-haritasi.md](04-yol-haritasi.md): aktif fazın görevleri ve bitti sayılma kriteri.
3. [05-calisma-kurallari.md](05-calisma-kurallari.md): git, araç, test ve gizlilik kuralları.
4. Aktif fazın ilgilendirdiği konu belgesi (aşağıdaki harita).

## Belge haritası

| Dosya | İçerik |
|---|---|
| [DURUM.md](DURUM.md) | Canlı durum: aktif faz, son yapılan, sıradaki adım. Her iş adımında güncellenir |
| [00-amac-ve-kapsam.md](00-amac-ve-kapsam.md) | Amaç, sistemin işleri, kapsam, kapsam dışı, başarı ölçütleri |
| [01-mimari.md](01-mimari.md) | Bileşenler ve neden ayrı oldukları, bağımlılık yönü, veri akışları, veri/state/cache, topoloji |
| [02-kavramlar.md](02-kavramlar.md) | Çekirdek kavramlar (öğe, manifest, worker, uygulama, iş, …) ve terimler |
| [03-sozlesmeler.md](03-sozlesmeler.md) | Manifest biçimi, hub HTTP API'si, worker sözleşmesi, CLI yüzü, env, sürümleme |
| [04-yol-haritasi.md](04-yol-haritasi.md) | Fazlar: görevler, bitti sayılma kriteri, sonuç |
| [05-calisma-kurallari.md](05-calisma-kurallari.md) | Git, uyumluluk politikası, araçlar, test, gizlilik, oturum düzeni |
| [06-ortam.md](06-ortam.md) | Host'tan istenenler: Windows + Docker Desktop, GPU, host yolları (`.env`), ComfyUI klasörü |
| [../schemas/manifest.schema.json](../schemas/manifest.schema.json) | Manifest JSON Schema'sı — `make schema` üretir, elle düzenlenmez |
| [kararlar/](kararlar/) | Karar kayıtları |

## Karar kayıtları

| No | Karar | Durum |
|---|---|---|
| [0001](kararlar/0001-repo-ve-belge-yapisi.md) | `mshub-platform/` tek şemsiye repo; belgeler `mshub-docs/` altında (dil: 0013) | kabul edildi |
| [0002](kararlar/0002-hub-daemon-ve-cli.md) | Sürekli açık hub Docker'ı yönetir; `mshub` CLI ince bir HTTP istemcisidir | kabul edildi |
| [0003](kararlar/0003-manifest-tabanli-ogeler.md) | Her model/uygulama `mshub.yaml` manifestli bir bileşendir; onu compose değil hub derler ve çalıştırır | kabul edildi |
| [0004](kararlar/0004-dosyalar-http-ile.md) | Girdi/çıktı dosyaları HTTP ile taşınır (yükle → iş → zip sonuç) | kabul edildi |
| [0005](kararlar/0005-agirliklar-kullanici-hf-cache.md) | Ağırlıkları kullanıcı HF cache'e indirir; öğeler salt-okur ve çevrimdışı bağlar | kabul edildi |
| [0006](kararlar/0006-gpu-paylasimi.md) | Tek GPU bir VRAM bütçesiyle paylaşılır; boştaki modeller LRU tahliye edilir, uygulamalar yalnız istekle | kabul edildi |
| [0007](kararlar/0007-her-yerde-python.md) | Hub, CLI ve worker'lar Python; ortak worker kütüphanesi yok; CLI host aracı | kabul edildi |
| [0008](kararlar/0008-comfyui-mevcut-klasor.md) | ComfyUI host'taki mevcut klasörden bağlanarak çalışır; imaj yalnız çalışma ortamını verir | kabul edildi |
| [0009](kararlar/0009-sam3-1-goruntu-yolu.md) | sam3 öğesi SAM 3.1 ağırlıklarını resmi `sam3` paketinin görüntü yoluyla çalıştırır; nokta istemi yok | kabul edildi |
| [0010](kararlar/0010-hunyuan3d-sekil-2-1-doku-2-0.md) | hunyuan3d öğesi şekli Hunyuan3D-2.1, dokuyu Hunyuan3D-2.0 ile üretir | kabul edildi |
| [0011](kararlar/0011-durum-hub-hesaplar.md) | Bir öğenin şu an çalışıp çalışamayacağını hub hesaplar; CLI renkle gösterir | kabul edildi |
| [0012](kararlar/0012-sam3d-objects.md) | sam3d öğesi SAM 3D Objects'i torch 2.8.0 cu128'de, modelleri GPU'ya sırayla alarak çalıştırır | kabul edildi |
| [0013](kararlar/0013-varsayilan-dil-ingilizce.md) | Repo İngilizce; README'ler ve belgeler Türkçe de okunur | kabul edildi |

## Belge kuralları

- Bir şey değişince eski anlatım silinir, yerine yenisi yazılır. Tarihçe notu
  bırakılmaz; tarihçe git'te ve karar kayıtlarındadır.
- Doğrulanmamış bilgiler **(?)** ile işaretlenir; doğrulanınca işaret kalkar.
- Token, anahtar ve parola hiçbir belgeye yazılmaz; yalnız nerede durdukları.
- Bileşenlere bağlantılar göreli yazılır (`../mshub-<bileşen>`). Mutlak host yolları
  belgelere yazılmaz; yalnız `.env`'de ([06-ortam.md](06-ortam.md)).
- İki dil birlikte güncellenir: İngilizcesi `mshub-docs/`, Türkçesi `mshub-docs/tr/`;
  çelişirse İngilizcesi geçerlidir (karar 0013).
- Yeni bir terim önce [02-kavramlar.md](02-kavramlar.md)'ye girer.
- Kod içi adlar (uçlar, alanlar, durumlar, env değişkenleri) İngilizce, olduğu gibi.
- Şablonlar: [_sablonlar/](_sablonlar/) (karar, plan, konu, varlık notu).
