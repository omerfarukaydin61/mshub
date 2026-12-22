# 0012 — sam3d öğesi SAM 3D Objects'i torch 2.8.0 cu128'de, modelleri GPU'ya sırayla alarak çalıştırır

Tarih: 2026-12-22 · Durum: kabul edildi

## Bağlam

Kullanıcı Meta'nın SAM 3D Objects modelini (görüntü + maske → nesnenin 3B'si) denemek
istedi (2026-12-22). SAM 3.1'in (sam3 öğesi) bir modu değil, ayrı kod ve ağırlık.

Resmi kurulum (`facebookresearch/sam-3d-objects`, `f91db41`, `doc/setup.md`):
- "A NVIDIA GPU with at least 32 Gb of VRAM", yalnız Linux;
- conda ortamı, CUDA 12.1 ve torch 2.5.1 cu121 sabitli (`sm_120` yok); kaolin, spconv,
  xformers, pytorch3d, flash-attn, gsplat; 88 satırlık `requirements.txt`'nin çoğu
  eğitim ve geliştirme içindir (bpy, wandb, sagemaker…);
- ağırlıklar `facebook/sam-3d-objects` (kapılı, ~13 GB); çalışırken MoGe
  (`Ruicheng/moge-vitl`) Hugging Face'ten, DINOv2 kodu torch.hub ile GitHub'dan yüklenir.

Kodun incelemesi (Faz 8):
- 32 GB'ın sebebi: pipeline yedi modeli ve iki koşul kodlayıcısını fp32 olarak aynı anda
  GPU'da kurar. Model çağrıları sıralıdır (koşul → seyrek yapı → yapısal latent → çözücüler).
- Dikkat katmanları varsayılan olarak torch `sdpa` kullanır; flash-attn yalnız A100/H100'de
  seçilir. xformers gerekmez.
- Varsayılan çağrı (`use_vertex_color=True`, son işleme ve doku pişirme kapalı) render
  yapmaz; gsplat ve nvdiffrast yalnız içe aktarılır ya da hiç kullanılmaz.
- kaolin'in NVIDIA wheel sayfasında `sm_120`'yi destekleyen en yeni torch için paket:
  torch 2.8.0 cu128 (2.9 ve sonrası için yok).

## Karar

Kullanıcı denemeyi istedi; VRAM sınırını ölçerek bulmak bu fazın işi.

- **Yığın:** Python 3.12, torch 2.8.0 + torchvision 0.23.0 cu128, kaolin 0.18.0,
  spconv-cu126 2.3.8, MoGe `a8c3734`. pytorch3d (`75ebeea`) ve gsplat (`2323de5`) CUDA
  12.8 devel aşamasında wheel olarak derlenir (RTX 20–50 mimarileri).
- **Kod:** `sam3d_objects` sabit commit'ten imaja konur (paket olarak kurulmaz). dinov2 kodu
  sabit commit'le torch.hub önbelleğine konur; konteyner GitHub'a çıkmaz.
- **VRAM:** modeller CPU'da kurulur; her model `forward`'undan hemen önce GPU'ya alınır, o
  an GPU'da olan CPU'ya iner. Tepe VRAM en büyük tek modelle sınırlanır. MoGe GPU'da kalır.
- **Arayüz:** görüntü + maske (beyaz = nesne) ya da saydam arka planlı görüntü. Çıktı köşe
  renkli GLB, gaussian splat PLY ve nesnenin yeri (pose). Maske için sam3 öğesi kullanılır;
  sam3d kendi içinde segmentasyon yapmaz.

Seçilmeyenler:
- Resmi yığın (torch 2.5.1 cu121): bu kartta çalışmaz.
- Ağırlıkları bf16'ya çevirip hepsini GPU'da tutmak: sırayla alma ölçülmeden çıktı
  kalitesini değiştiren bir adım; gerekirse ölçümle yeniden düşünülür.
- Doku pişirme (`with_texture_baking`) ve sahne yerleşimi iyileştirmesi: render yolu
  (nvdiffrast/gsplat) ister; ilk sürümde yok, havuza.

## Sonuç

- 16 GB kartta tek model GPU'da: tepe VRAM ve istek süresi Faz 8 Sonuç'unda.
- Her istekte modeller CPU ↔ GPU taşınır; süreye eklenen pay ölçülür.
- Konteyner RAM'i: bekleyen modeller CPU'da (~13 GB fp32); Docker VM'i 25 GB.
