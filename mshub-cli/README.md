# mshub-cli

`mshub` komutu: hub'ın ince HTTP istemcisi. Girdi dosyalarını yükler, sonuçları
bulunulan klasöre indirir, uygulama arayüzlerini tarayıcıda açar. Host aracıdır;
Dockerfile'ı ve compose servisi yoktur ([../mshub-docs/kararlar/0007-her-yerde-python.md](../mshub-docs/kararlar/0007-her-yerde-python.md)).

Dil / çatı: Python ≥ 3.12, `httpx`, `rich` (`uv`).

## Kurulum ve çalıştırma

```bash
uv tool install --editable ./mshub-cli     # şemsiye kökünden (Faz 3)
mshub ls
mshub info sam3
mshub run sam3 --image foto.jpg --prompt "car"
uv run pytest                              # bu dizinde
```

## Ortam değişkenleri

| Değişken | Örnek | Açıklama |
|---|---|---|
| `MSHUB_URL` | `http://127.0.0.1:7700` | hub taban adresi (Windows kullanıcı env'i) |

## Komutlar

[03-sozlesmeler.md §5](../mshub-docs/03-sozlesmeler.md#5-cli-yüzü-kullanıcı--cli).
