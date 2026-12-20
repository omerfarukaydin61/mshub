# 0002 — Sürekli açık hub Docker'ı yönetir; `mshub` CLI ince bir HTTP istemcisidir

Tarih: 2026-12-21 · Durum: kabul edildi

## Bağlam

Modeller istek gelince başlamalı, bir süre sıcak kalmalı ve boşta durmalı. Hepsi tek bir
16 GB GPU'yu paylaşıyor. İki seçenek vardı:

| Seçenek | Bedeli |
|---|---|
| A. Docker'da hub servisi (Docker soketiyle) + ince CLI | sürekli açık bir konteyner; soket erişimi root'a denk |
| B. Yalnız CLI; konteynerler boşta kendini durdurur | GPU hesabı, kuyruk ve durum mantığı her CLI çağrısında; iki terminal aynı modeli başlatınca yarış; yardım ve durum için merkezi bir yer yok |

## Karar

Seçenek A (kullanıcı seçti). `mshub-hub` küçük bir FastAPI servisidir:
- sürekli açık (`restart: unless-stopped`), GPU'suz;
- `127.0.0.1`'e bağlı, `/var/run/docker.sock` bağlı;
- katalog, derlemeler, yaşam döngüsü, GPU hakemliği, iş kuyrukları ve boşta toplama
  onundur.

`mshub-cli` host'a kurulur ve yalnız hub'ın HTTP API'siyle konuşur.

## Sonuç

- Neyin çalıştığının ve neyin boş olduğunun tek doğrusu tek yerde tutulur; eşzamanlı CLI
  çağrıları güvenlidir.
- Hub tek hata noktasıdır. Veritabanı tutmaz; yeniden başlayınca çalışan konteynerleri
  etiketlerinden sahiplenir.
- Docker soketi erişimi yüzünden hub asla `127.0.0.1` dışını dinlememelidir.
