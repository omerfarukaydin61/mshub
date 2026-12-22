# Amaç ve kapsam

## Amaç

Bu PC'deki her ML modelini ve ML servisini **herhangi bir klasörden tek bir CLI
komutuyla** kullanılabilir kılan yerel bir merkez. Hangi modelin nasıl kurulduğunu,
hangi Python ortamını istediğini ya da ne kadar GPU tuttuğunu hatırlamak gerekmez. Her
model ya da servis kendi Docker konteynerinde çalışır. Hub bu konteyneri istek gelince
başlatır, bir süre sıcak tutar ve boşta kalınca durdurur; böylece tek GPU sıradaki işe
boş kalır.

## Sistemin işleri

1. **Katalog ve yardım.** `mshub` (ya da `mshub ls`), mevcut her model ve servisi tek
   satırlık açıklaması ve renkli durumuyla listeler: yeşil `ready` (açık), turuncu `startable`
   (soğuk başlar), kırmızı `blocked` (ağırlık, VRAM ya da bağlama yok) ve gerekçesi. `mshub info <ad>` tam yardımı basar: ne yaptığı, her parametrenin tipi ve
   varsayılanı, çıktılar, örnekler, VRAM ihtiyacı ve ağırlıkların nereden geldiği.
2. **Modelde tek seferlik çıkarım.** Herhangi bir klasörden
   `mshub run sam3 --image street.jpg --prompt "car"`:
   - `sam3` konteyneri çalışmıyorsa hub onu başlatır (model GPU'ya yüklenir);
   - işi çalıştırır;
   - CLI çıktıları bulunulan klasöre (ya da `--out`) yazar.

   Konteyner, modelin boşta kalma süresi boyunca sıcak kalır; sonraki `run` beklemeden
   başlar.
3. **Web arayüzlü etkileşimli servisler.** `mshub open comfyui`: hub gerekirse imajı
   derler, konteyneri başlatır, CLI web arayüzünü tarayıcıda açar.
4. **GPU paylaşımı.** Hub her öğenin ne kadar VRAM istediğini bilir. Yenisi sığmazsa
   önce boştaki modelleri durdurur (en uzun süredir kullanılmayan önce). Meşgul bir
   modeli ya da açık bir uygulamayı sessizce kapatmaz.
5. **Yaşam döngüsü komutları.** `mshub ps`, `mshub stop <ad>`, `mshub logs <ad>`,
   `mshub build <ad>`; bir modeli daha uzun sıcak tutmak için `--keep 30m`.

## Kapsam (ilk sürüm)

- Hub servisi (`mshub-hub`), CLI (`mshub-cli`) ve CPU test öğesi (`services/echo`).
- Model öğeleri: **sam3** (SAM 3.1; metin ya da örnek kutu istemiyle görüntü
  segmentasyonu, [kararlar/0009](kararlar/0009-sam3-1-goruntu-yolu.md)) ve
  **hunyuan3d** (görüntü → 3B mesh: şekil Hunyuan3D-2.1, isteğe bağlı doku Hunyuan3D-2.0;
  [kararlar/0010](kararlar/0010-hunyuan3d-sekil-2-1-doku-2-0.md)).
- Uygulama öğesi: **comfyui**, host'taki mevcut ComfyUI klasöründen.
- Tek makine: Windows 11, Docker Desktop (WSL2), tek NVIDIA GPU ([06-ortam.md](06-ortam.md)).

## Kapsam dışı

- **Ağırlık indirme.** Ağırlıkları kullanıcı Hugging Face cache'ine indirir
  (`hf download …`). Hub yalnız varlıklarını denetler; eksikse tam indirme komutunu
  söyler ([kararlar/0005](kararlar/0005-agirliklar-kullanici-hf-cache.md)).
- Başka makinelerden erişim, kimlik doğrulama, çok kullanıcı. Hub yalnız `127.0.0.1`'i
  dinler.
- Birden çok GPU, uzak GPU sunucuları, Kubernetes.
- Eğitim ve ince ayar; yalnız çıkarım ve etkileşimli servisler.
- Hub için web paneli (ertelendi; arayüz CLI'dır).
- Öğeleri Docker dışında çalıştırmak (ör. ComfyUI'nin Windows `.venv`'i).

## Başarı ölçütleri

- Herhangi bir klasörden (ör. `C:\Users\…\Pictures`),
  `mshub run sam3 --image x.jpg --prompt "<kavram>"` maskeleri, bindirme görüntüsünü ve
  JSON'u o klasöre yazar.
  - Soğuk başlangıç (konteyner kapalı, ağırlıklar cache'te): RTX 5070 Ti'de **2 dk**
    içinde biter (Faz 4'te ölçüldü: 39–52 sn).
  - Sıcak çağrı (konteyner açık): mshub'ın modelin kendi çıkarım süresine eklediği iş
    yükü **< 1 sn**.
- Boşta kalma süresi dolunca model konteyneri kalkar ve VRAM'i boşalır (`nvidia-smi`).
- `mshub open comfyui`, kullanıcının modelleri ve custom node'larıyla ComfyUI arayüzünü
  gösterir: ilk derlemeden sonra **3 dk**, sonraki açılışlarda **< 60 sn** içinde
  (Faz 5'te ölçüldü: ilk 172–176 sn, sonraki 17–23 sn).
- `hunyuan3d` boştayken ve ikisi birlikte sığmıyorken `sam3` çalıştırılırsa:
  - `hunyuan3d` otomatik durdurulur ve `sam3` çalışır;
  - VRAM'i bir uygulama tutuyorsa CLI onu kapatmaz; durumu bildirir ve `--evict` ister.
- `mshub ls` / `mshub info <ad>` hiçbir konteyner başlatmadan **< 1 sn**'de cevap verir
  ve bir modelin kabul ettiği her parametreyi gösterir.
- Yeni model eklemek şundan ibarettir: Dockerfile'ı, worker sözleşmesine uyan bir worker'ı
  ve `mshub.yaml`'ı olan yeni bir `services/<ad>/` dizini. Hub ya da CLI kodunda **değişiklik
  yok**.
