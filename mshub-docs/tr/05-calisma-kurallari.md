# Çalışma kuralları

## Git

- **Kimlik:** bu repoda `git config user.name` / `user.email` neye çözülüyorsa o (bugün:
  global `~/.gitconfig`). `--author`, `-c user.*` ya da `GIT_AUTHOR_*` /
  `GIT_COMMITTER_*` ile asla ezilmez. Yapay zekâ atıf satırı ya da trailer eklenmez.
- **İzin:** kullanıcı açıkça istemeden commit, tag, remote açma ya da push yapılmaz.
- **Mesaj formatı:** konu satırı yalnız sürümdür; gövde 67 sütunluk banner'dır. Değişiklik
  açıklamaları Türkçe. Sürümler `v0.0.1`'den başlar; kullanıcı aksini söylemedikçe her
  commit'te bir yama adımı artar:

  ```
  v0.0.1
  *******************************************************************
  *  Tarih: yyyy-mm-dd                                              *
  *  Yazanlar: <git user.name>                                      *
  *  Gelistirmeler:                                                 *
  *   - <değişiklik>                                                *
  *                                                                 *
  *  Versiyon: v0.0.1                                               *
  *******************************************************************
  ```
- **Tek repo:** `mshub-platform/` tek git reposudur; bileşen dizinlerinde asla `git init`
  yapılmaz. Platformun parçası olmayan deneme projeleri şemsiyenin dışında açılır.
- **Commit kapsamı:** birlikte değişen bileşenler (bir sözleşmenin iki tarafı) ve
  değişikliği anlatan belgeler tek commit'e girer.
- **Yayın:** `<bileşen>/vX.Y.Z` tag'leri, yalnız kullanıcı isteyince.
- **Uzak repo:** GitHub, herkese açık. Kişisel bilgi, mutlak host yolu ve sır commit'lenmez.

## Uyumluluk politikası

Geriye uyumluluk yok. Bir davranış, uç, manifest alanı, env değişkeni ya da yol
değişince eskisi aynı commit'te kaldırılır. Takma ad, geri düşüş, eskimiş yol ya da
"şimdilik ikisi de kalsın" olmaz. Belgeler yalnız yeni durumu anlatacak şekilde yeniden
yazılır. Tek istisna dış bir sistemin dayattığı kısıtlardır; bunlar asla varsayılmaz,
kullanıcıya sorulur.

## Dil

Repodaki her şey İngilizcedir; README'ler ve belgeler Türkçe de bulunur (`README.tr.md`,
`mshub-docs/tr/`) ve iki dil aynı işte güncellenir ([kararlar/0013](kararlar/0013-varsayilan-dil-ingilizce.md)).

## Araçlar

- Servis olarak çalışan her şey Docker'da çalışır. Host'a gereken: Docker Desktop, git ve
  `uv` (CLI için).
- Python bileşenleri:
  - `uv` projesi (`pyproject.toml` + `uv.lock`), imajlarda Python 3.12;
  - `pytest` ile test, `ruff` ile lint ve biçimlendirme;
  - ağır GPU çatıları kesin sürümle, ayrı bir Dockerfile katmanında sabitlenir.
- Kod yazılmadan önce kütüphane API'leri güncel belgelerden (Context7) denetlenir. Model
  kütüphaneleri (SAM 3, Hunyuan3D, ComfyUI) hızlı değişir.
- Geçici dosyalar repo kökünde `.tmp/<iş>/` altına gider (gitignore'da). İş sonunda
  silinir; kalan bir şey varsa raporda söylenir.

## Test ve doğrulama

- Bir şey çalıştırılmadan önce neyi test ettiği bir cümleyle söylenir.
- "Çalışıyor" denmesi için:
  - fazın bitti kriteri bu PC'de, gerçek hub ve Docker'la denetlenmiş olmalı;
  - ölçüm fazın Sonuç'una yazılmış olmalı.
- Doğrulanamayan adımlar (eksik ağırlık, ağ, GPU) raporda "denenmedi" diye ayrılır;
  asla çalışıyor denmez.
- Docker kalıntıları:
  - test konteynerleri `--rm` ile koşar;
  - test imajları (`:test`, `:dev`, `<none>`) iş sonunda silinir;
  - yeni sürüm derlenince eski sürüm etiketli `mshub-*` imajları budanır (çalışan bir
    konteynerin kullandığı asla);
  - veri tutan volume'lar (HF cache, `mshub-comfyui-venv`) hiçbir temizlikte silinmez;
  - son rapor neyin silindiğini ve ne kadar yer açıldığını söyler.

## Gizlilik ve güvenlik

- HF token'ı host'ta `hf auth login`'in koyduğu yerde kalır. Konteynerlere asla bağlanmaz
  (worker'lar çevrimdışı çalışır). Belgeye, koda, loga ya da sohbete asla yazılmaz.
- Hub yalnız `127.0.0.1`'e bağlanır; Docker soketini o tutar.
- Kullanıcı görüntüleri ve çıktıları commit'lenmez; test düzenekleri sentetik ya da
  herkese açık verilerdir.

## Oturum düzeni

- Oturum başında: [README.md](README.md) → [DURUM.md](DURUM.md) →
  [04-yol-haritasi.md](04-yol-haritasi.md)'nde aktif faz.
- Bir iş adımı bitince görev işaretlenir ve [DURUM.md](DURUM.md) güncellenir. Kararlar
  `kararlar/`'a yazılır. Sözleşme ya da mimari değiştiyse belgesi aynı adımda güncellenir.
- Faz sonunda durulur, "Sonuç" yazılır. Sonraki faza kullanıcı onayıyla geçilir.
