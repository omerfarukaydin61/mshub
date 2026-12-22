# 0009 — sam3 öğesi SAM 3.1 ağırlıklarını resmi `sam3` paketinin görüntü yoluyla çalıştırır; nokta istemi yok

Tarih: 2026-12-21 · Durum: kabul edildi

## Bağlam

Kullanıcının HF cache'inde `facebook/sam3` değil, **`facebook/sam3.1`** var
(`sam3.1_multiplex.pt`, 3,5 GB). Model kartı: "yalnız checkpoint; Transformers entegrasyonu
yok", kod `facebookresearch/sam3`. SAM 3.1'in duyurusu yalnız video izlemeyi (Object
Multiplex) anlatır; tek görüntü için resmi bir 3.1 yolu belgelenmemiş. Faz 4 başında
(`sam3` commit `8a0d491`, torch 2.10.0+cu128, RTX 5070 Ti) denendi:

| Yol | Sonuç |
|---|---|
| `build_sam3_image_model` + 3.1 checkpoint | yalnız `backbone.vision_backbone.convs.3.*` eksik: görüntü omurgasının zaten attığı (`scalp=1`) 0,5× seviye. Metin istemi: kamyon 1 (0,87), tekerlek 4, pencere 6; poşet 4 (0,89). Maskeler kenara oturuyor. Sıcak: görüntü + 3 istem 0,2 sn; tepe VRAM 5,0 GB; yükleme 28 sn |
| Kutu istemi aynı yolda | kutu bir **örnek** (exemplar): "buna benzeyen bütün nesneler"; pozitif ve negatif olabilir. Kamyon kutusu → 1 örnek (0,99) |
| Nokta / tek nesne kutusu (SAM 1 görevi, `enable_inst_interactivity`) | izleyici ağırlıkları gerekir; 3.1'in izleyicisi multiplex düzeninde, beklenen 309 anahtarın **hepsi eksik**. Çıktı eğitilmemiş ağırlıkla rastgele (skor ≈ 0,5) |
| Resmi 3.1 video tahmincisi, görüntü tek kare video olarak | bu commit'te kendi içinde kırık: `init_state()` beklenmeyen `offload_state_to_cpu` alıyor; yükleme 42 sn |
| `pytorch/pytorch:2.16.0-cuda13.2` tabanı (06'daki ortak taban) | `sam3`, torch 2.16'da kaldırılan `torch.jit.script`'i kullanıyor; içe aktarma hatası |

Seçenekler (kullanıcıya soruldu): 3.1'i noktasız kullanmak; `facebook/sam3`'ü de indirip
resmi görüntü yoluna (nokta dahil) geçmek; ikisini birden yüklemek.

## Karar

- Kullanıcı seçti: **SAM 3.1, noktasız.**
- Ağırlık: `facebook/sam3.1`, yalnız `sam3.1_multiplex.pt`.
- Çıkarım: resmi `sam3` paketi, commit'e sabitli (uv git kaynağı):
  - `build_sam3_image_model(checkpoint_path=…, load_from_HF=False)`;
  - `Sam3Processor`;
  - bf16 autocast, Meta'nın örnekleri gibi.
- İstemler:
  - `--prompt`: metin kavramı;
  - `--box`: pozitif örnek kutuları;
  - `--exclude`: negatif örnek kutuları.

  Herhangi birinin verilmesi yeter. `--points` kalktı.
- Taban: `uv` + PyTorch'un cu128 index'inden **torch 2.10.0** (Meta'nın README'sindeki
  sürüm; cu128 tekerleklerinde `sm_120` var). Ortak `2.16.0-cuda13.2` tabanı bu öğede
  kullanılmaz (06'daki "öğe kendi fazında gerekçesiyle sabitler" kuralı).

## Sonuç

- Kullanıcı yeni bir şey indirmez. Hub'ın ipucu: `hf download facebook/sam3.1 --include "sam3.1_multiplex.pt"`.
- "Tek nesne" segmentasyonu yok: kutu, kutudakine benzeyen bütün örnekleri bulur.
  Tek nesne gerekirse ya kutu sıkı çizilip `--threshold` yükseltilir ya da sonradan
  `facebook/sam3` ile bir nokta/kutu öğesi eklenir (04, bekleyen işler havuzu).
- 3.1 checkpoint'ini görüntü modeline yüklemek Meta'nın belgelediği bir kullanım değil.
  `sam3` commit'i değişirse anahtar uyumu yeniden denetlenir: worker, eksik anahtar
  `convs.3` dışına taşarsa açılışta hata verir.
- torch 2.10 / `sam3` ikilisi diğer öğelerden ayrı kilitlenir; ortak taban güncellemesi
  bu öğeyi etkilemez.
