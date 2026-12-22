# 0007 — Hub, CLI ve worker'lar Python; ortak worker kütüphanesi yok; CLI host aracı

Tarih: 2026-12-21 · Durum: kabul edildi

## Bağlam

Bütün modeller Python/PyTorch. Hub'a Docker SDK'sı ve bir HTTP sunucusu gerekiyor. CLI
Windows'ta herhangi bir klasörden çalışmalı. Ortak bir "worker SDK'sı" paketi worker
başına birkaç düzine tekrarlı satırı kaldırırdı; ama her worker imajını onun tek bir
sürümüne bağlardı.

## Karar

- Her yerde Python; projeler ve kilit dosyaları için `uv`.
  - hub: Python 3.12, FastAPI, docker SDK (`docker` paketi), pydantic.
  - CLI: Python ≥ 3.12, `httpx2`, `rich`. `uv tool install --editable ./mshub-cli` ile
    kurulur; böylece host Python'unda çalışır ve `PATH`'te `mshub` olarak bulunur.
  - worker'lar: sabitlenmiş CUDA 12.8+ PyTorch taban imajı üzerinde Python + modelin
    kendi yığını; iki sözleşme ucu için FastAPI.
- Ortak worker kütüphanesi yok. Her worker sözleşmeyi kendisi gerçekler; `services/echo`
  kopyalanacak referans gerçeklemedir.
- `mshub-cli` konteyner değil host aracıdır: Dockerfile'ı ve compose servisi yoktur.
  Yine de kendi dizini, testleri ve sürümü olan bir bileşendir.

## Sonuç

- Repo boyunca tek dil ve tek araç zinciri.
- Sözleşme değişiklikleri her worker'a elle uygulanır (worker sayısı az; aynı commit).
- `check_component`, `mshub-cli`'ın Dockerfile'ı olmadığını uyaracak; cevabı bu karardır.
