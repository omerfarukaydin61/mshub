# mshub-cli

[English](README.md) · Türkçe

`mshub` komutu: hub'ın ince HTTP istemcisi.
- Öğenin manifestinden bayrak kurar, girdi dosyalarını yükler.
- İşi izler, sonucu bulunulan klasöre üzerine yazmadan açar.
- Uygulama arayüzlerini tarayıcıda açar.

Host aracıdır; Dockerfile'ı ve compose servisi yoktur
([../mshub-docs/tr/kararlar/0007-her-yerde-python.md](../mshub-docs/tr/kararlar/0007-her-yerde-python.md)).

Dil / çatı: Python ≥ 3.12, `httpx2`, `rich` (`uv`). Argümanlar stdlib `argparse` ile.

## Kurulum ve çalıştırma

```powershell
uv tool install --editable ./mshub-cli     # şemsiye kökünden; mshub PATH'e girer
setx MSHUB_URL http://127.0.0.1:7700       # bir kez; sonra yeni terminal aç

mshub                                      # durum tablosu: her öğe yeşil / turuncu / kırmızı
mshub info echo
mshub run echo --msg merhaba --file .\bir.jpg
mshub ps
```

Testler (bu dizinde): `uv run pytest`. Testler taklit bir hub'a karşı koşar
(httpx2 `MockTransport`); gerçek hub gerekmez.

## Agent skill'i

`skill/SKILL.md` başka Claude oturumlarına mshub'ın nasıl kullanılacağını anlatır:
`mshub` ile durum, `info` ile parametreler, `run --json` ile iş, çıkış koduyla sonuç.
Bayrakları ve modelleri tekrar etmez, onları CLI'dan öğretir. Kurulum: şemsiye kökünde
`make install-skill`.

## Ortam değişkenleri

| Değişken | Örnek | Açıklama |
|---|---|---|
| `MSHUB_URL` | `http://127.0.0.1:7700` | hub taban adresi (Windows kullanıcı env'i); varsayılanı yok |

## Komutlar

Komutlar, bayrak kuralları ve çıkış kodları
[03-sozlesmeler.md §5](../mshub-docs/tr/03-sozlesmeler.md#5-cli-yüzü-kullanıcı--cli)'te.

## Modüller (`src/mshub_cli/`)

| Modül | İş |
|---|---|
| `cli.py` | komutlar, iş yoklama (Ctrl+C ile iptal), `main` |
| `client.py` | hub API istemcisi; hata nesnesi → `CliError`, ulaşılamayan hub → çıkış 3 |
| `params.py` | manifest parametrelerinden `run` bayrakları ve tip dönüşümü |
| `output.py` | sonuç zip'ini güvenli ve üzerine yazmadan açma |
| `render.py` | tablolar; `info`, `run --help` ve `docs` için tek kaynaktan markdown yardım |
| `errors.py` | çıkış kodları ve hub hata kodu eşlemesi (03 §4) |
