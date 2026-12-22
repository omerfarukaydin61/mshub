# mshub-platform

[English](README.md) · Türkçe

**mshub — model ve servis merkezi.** Bu PC'deki ML modellerini ve servislerini herhangi
bir klasörden tek komutla kullanmak için yerel hub. Her model kendi Docker konteynerinde,
istek gelince açılır, bir süre sıcak kalır, boşta kapanır; tek GPU bir VRAM bütçesiyle
paylaşılır.

```bash
mshub ls                                          # katalog: ne var, durumu, ağırlıklar
mshub info sam3                                   # tam yardım: parametreler, örnekler
mshub run sam3 --image foto.jpg --prompt "car"    # sonuçlar bu klasöre
mshub open comfyui                                # arayüzü tarayıcıda aç
mshub ps                                          # çalışanlar, kalan boşta süresi, VRAM
```

| Bileşen | Rol |
|---|---|
| `mshub-hub` | sürekli açık hub: katalog, derleme, yaşam döngüsü, GPU hakemliği, işler |
| `mshub-cli` | `mshub` komutu (host aracı) |
| `services/echo` | CPU test öğesi |
| `services/sam3` | SAM 3.1 segmentasyonu |
| `services/hunyuan3d` | görüntü → 3B (şekil Hunyuan3D-2.1, doku 2.0) |
| `services/sam3d` | görüntü + maske → nesnenin 3B'si, SAM 3D Objects (geliştiriliyor) |
| `services/comfyui` | mevcut ComfyUI klasörünün çalışma ortamı |
| `mshub-docs` | belgeler — buradan başlayın: [mshub-docs/tr/README.md](mshub-docs/tr/README.md) |

## Hızlı başlangıç

Gerekenler (Docker Desktop, NVIDIA GPU, `uv`):
[mshub-docs/tr/06-ortam.md](mshub-docs/tr/06-ortam.md).

```bash
cp .env.example .env                        # host yollarını düzenle (ComfyUI yolları isteğe bağlı)
make build                                  # hub'ı derle + ayağa kaldır
uv tool install --editable ./mshub-cli      # mshub komutu
setx MSHUB_URL http://127.0.0.1:7700        # bir kez; sonra yeni terminal aç
make install-skill                          # Claude oturumları mshub'ı bulsun (isteğe bağlı)
mshub                                       # durum: ● ready · ● startable · ● blocked
```

Hub: `http://127.0.0.1:7700` (yalnız localhost).
