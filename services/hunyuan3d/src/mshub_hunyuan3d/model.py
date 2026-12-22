"""Hunyuan3D şekil (2.1) ve doku (2.0) üretimi (karar 0010): yalnız konteynerde içe aktarılır.

Ağırlıklar salt-okur HF cache'ten (`HF_HUB_OFFLINE=1`). Upstream'in `from_pretrained`'leri
modeli `~/.cache/hy3dgen`'e kopyalamaya çalışır; onun yerine dosyalar cache'te bulunur.

- Şekil: DiT checkpoint'i model, VAE ve görüntü kodlayıcısını (DINOv2) birlikte taşır;
  `from_single_file` ile yüklenir, açılışta GPU'ya.
- Doku: delight + paint modelleri ilk doku isteğinde RAM'e yüklenir. İstekte şekil modeli
  RAM'e, doku modelleri GPU'ya geçer; boyamadan sonra tersi (ikisi birlikte 16 GB'a sığmaz).
"""

from __future__ import annotations

import contextlib
import ctypes
import io
import logging
import os
import time
from pathlib import Path
from typing import Any

import torch
from diffusers import AutoencoderKL, DDIMScheduler, EulerAncestralDiscreteScheduler
from huggingface_hub import hf_hub_download, snapshot_download
from hy3dgen.texgen import Hunyuan3DPaintPipeline, Hunyuan3DTexGenConfig
from hy3dgen.texgen.hunyuanpaint.pipeline import HunyuanPaintPipeline
from hy3dgen.texgen.hunyuanpaint.unet.modules import UNet2p5DConditionModel
from hy3dgen.texgen.utils.dehighlight_utils import Light_Shadow_Remover
from hy3dgen.texgen.utils.multiview_utils import Multiview_Diffusion_Net
from hy3dshape.pipelines import Hunyuan3DDiTFlowMatchingPipeline
from hy3dshape.postprocessors import FaceReducer
from PIL import Image, ImageDraw
from rembg import new_session, remove
from transformers import CLIPImageProcessor, CLIPTextModel, CLIPTokenizer

from mshub_hunyuan3d.core import Query, Shape, clear_faint_alpha

log = logging.getLogger("mshub_hunyuan3d")

CHECKPOINT = "model.fp16.ckpt"
CONFIG = "config.yaml"
# Yüzey çıkarımında tek seferde işlenen nokta sayısı. Ölçüm (octree 256, 50 adım): gradio'nun
# 200000'i tepe VRAM'i 13,7 GB'a çıkarıyor; 20000 aynı süre ve aynı mesh ile 8,7 GB.
NUM_CHUNKS = 20_000

DELIGHT = "hunyuan3d-delight-v2-0"
PAINT = "hunyuan3d-paint-v2-0"
# Dokudan önce mesh bu üçgen sayısına indirilir (upstream FaceReducer'ın varsayılanı;
# gradio uygulamaları da öyle yapar): UV açma (xatlas) ve boyama bu boyutu bekler.
TEXTURE_FACES = 40_000


def snapshot_revision(path: str) -> str | None:
    """`…/snapshots/<commit>/…` yolundan commit'i çıkarır."""
    parts = Path(path).parts
    if "snapshots" in parts:
        index = parts.index("snapshots")
        if index + 1 < len(parts):
            return parts[index + 1]
    return None


def warmup_image() -> Image.Image:
    """Saydam zeminde beyaz bir daire: ısınma için arka plansız, basit bir nesne."""
    image = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((64, 64, 192, 192), fill=(255, 255, 255, 255))
    return image


def release_ram() -> None:
    """Serbest kalan bellek parçalarını işletim sistemine geri verir (glibc `malloc_trim`).

    Yüklemedeki fp32 → fp16 dönüşümleri ve takastaki kopyalar boşalan alanı süreçte tutuyor:
    ölçümde (Faz 6) RSS 12,8 GB → 8,6 GB. Docker VM'inin RAM'i sınırlı; tutulan her GB
    sayfa önbelleğinden (ağırlık dosyaları) ve takas alanından gidiyor.
    """
    ctypes.CDLL("libc.so.6").malloc_trim(0)


def ms_since(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


class Multiview(Multiview_Diffusion_Net):
    """Upstream'in çok görüntülü boyama ağı; pipeline imajdaki sabitli sınıflardan kurulur.

    Upstream `DiffusionPipeline.from_pretrained(custom_pipeline=…)` kullanır; diffusers 0.43
    ağırlık klasöründeki `unet/modules.py`'yi `trust_remote_code` olmadan çalıştırmaz. Burada
    bileşenler tek tek yüklenir: HF cache'ten kod çalışmaz. `__call__` upstream'inki.
    """

    def __init__(self, config: Hunyuan3DTexGenConfig) -> None:
        self.device = config.device
        self.view_size = 512
        path = config.multiview_ckpt_path
        f16 = {"torch_dtype": torch.float16}
        pipeline = HunyuanPaintPipeline(
            vae=AutoencoderKL.from_pretrained(path, subfolder="vae", **f16),
            text_encoder=CLIPTextModel.from_pretrained(path, subfolder="text_encoder", **f16),
            tokenizer=CLIPTokenizer.from_pretrained(path, subfolder="tokenizer"),
            unet=UNet2p5DConditionModel.from_pretrained(os.path.join(path, "unet"), **f16),
            scheduler=DDIMScheduler.from_pretrained(path, subfolder="scheduler"),
            feature_extractor=CLIPImageProcessor.from_pretrained(
                path, subfolder="feature_extractor"
            ),
        )
        # upstream'in `hunyuanpaint` (turbo değil) ayarı
        pipeline.scheduler = EulerAncestralDiscreteScheduler.from_config(
            pipeline.scheduler.config, timestep_spacing="trailing"
        )
        pipeline.set_progress_bar_config(disable=True)
        self.pipeline = pipeline.to(self.device)


class Painter(Hunyuan3DPaintPipeline):
    """Upstream doku pipeline'ı; modeller `config.device`'ta (RAM) kurulur, `move` ile taşınır."""

    def load_models(self) -> None:
        self.models["delight_model"] = Light_Shadow_Remover(self.config)
        self.models["multiview_model"] = Multiview(self.config)

    def move(self, device: str) -> None:
        for model in self.models.values():
            model.device = device
            model.pipeline.to(device)


def load_painter(repo: str) -> tuple[Painter, dict[str, Any]]:
    root = snapshot_download(repo, allow_patterns=[f"{DELIGHT}/*", f"{PAINT}/*"])
    missing = [name for name in (DELIGHT, PAINT) if not os.path.isdir(os.path.join(root, name))]
    if missing:
        patterns = " ".join(f'--include "{name}/*"' for name in (DELIGHT, PAINT))
        raise RuntimeError(
            f"doku ağırlıkları cache'te yok ({', '.join(missing)}): hf download {repo} {patterns}"
        )
    config = Hunyuan3DTexGenConfig(os.path.join(root, DELIGHT), os.path.join(root, PAINT), PAINT)
    config.device = "cpu"  # şekil modeli GPU'dayken ikisi birlikte sığmaz
    info = {"repo": repo, "subfolders": [DELIGHT, PAINT], "revision": snapshot_revision(root)}
    return Painter(config), info


class Hunyuan3DShape:
    def __init__(
        self, pipeline: Any, session: Any, model_info: dict[str, Any], texture_repo: str
    ) -> None:
        self.pipeline = pipeline
        self.session = session
        self.model_info = model_info
        self.texture_repo = texture_repo
        self.painter: Painter | None = None
        self.texture_info: dict[str, Any] = {}

    def generate(self, image: Image.Image, query: Query, remove_bg: bool) -> Shape:
        timings: dict[str, int] = {}
        started = time.perf_counter()
        if remove_bg:
            rgba = remove(image.convert("RGB"), session=self.session, bgcolor=[255, 255, 255, 0])
            rgba = clear_faint_alpha(rgba)
        else:
            rgba = image.convert("RGBA")
        timings["remove_bg"] = ms_since(started)

        started = time.perf_counter()
        generator = torch.Generator().manual_seed(query.seed)
        with torch.inference_mode():
            meshes = self.pipeline(
                image=rgba,
                num_inference_steps=query.steps,
                guidance_scale=query.guidance,
                generator=generator,
                octree_resolution=query.octree_resolution,
                num_chunks=NUM_CHUNKS,
                enable_pbar=False,
            )
        torch.cuda.empty_cache()
        timings["shape"] = ms_since(started)
        mesh = meshes[0]
        if mesh is None or len(mesh.faces) == 0:
            raise RuntimeError(
                "yüzey çıkarılamadı (boş mesh); farklı bir görüntü, --seed ya da daha fazla "
                "--steps deneyin"
            )

        info: dict[str, Any] = {"model": self.model_info}
        if query.texture:
            mesh = self.texture(mesh, rgba, timings)
            info["texture_model"] = self.texture_info

        started = time.perf_counter()
        exported = mesh.export(file_type=query.format)
        data = exported.encode("utf-8") if isinstance(exported, str) else exported
        timings["export"] = ms_since(started)

        return Shape(
            data=data,
            faces=len(mesh.faces),
            vertices=len(mesh.vertices),
            image=rgba,
            background_removed=remove_bg,
            info={**info, "timings_ms": timings},
        )

    def texture(self, mesh: Any, rgba: Image.Image, timings: dict[str, int]) -> Any:
        if self.painter is None:
            started = time.perf_counter()
            self.painter, self.texture_info = load_painter(self.texture_repo)
            release_ram()
            timings["texture_load"] = ms_since(started)
            log.info("doku modelleri RAM'e yüklendi (%.1f sn)", timings["texture_load"] / 1000)
        painter = self.painter

        started = time.perf_counter()
        mesh = FaceReducer()(mesh, max_facenum=TEXTURE_FACES)
        timings["face_reduce"] = ms_since(started)

        started = time.perf_counter()
        self.pipeline.to("cpu")
        torch.cuda.empty_cache()
        try:
            painter.move("cuda")
            release_ram()
            timings["swap_in"] = ms_since(started)
            started = time.perf_counter()
            mesh = painter(mesh, image=rgba)  # upstream kendi içinde no_grad
            timings["texture"] = ms_since(started)
        finally:
            # hata da olsa şekil modeli GPU'ya döner: sonraki istek her zaman aynı durumda başlar
            started = time.perf_counter()
            painter.move("cpu")
            torch.cuda.empty_cache()
            self.pipeline.to("cuda")
            release_ram()
            timings["swap_out"] = ms_since(started)
        return mesh


def load(repo: str, subfolder: str, texture_repo: str) -> Hunyuan3DShape:
    started = time.perf_counter()
    config_path = hf_hub_download(repo, f"{subfolder}/{CONFIG}")
    ckpt_path = hf_hub_download(repo, f"{subfolder}/{CHECKPOINT}")
    log.info("checkpoint: %s", ckpt_path)
    pipeline = Hunyuan3DDiTFlowMatchingPipeline.from_single_file(
        ckpt_path, config_path, device="cuda", dtype=torch.float16
    )
    # rembg modeli imajda (U2NET_HOME); bulamazsa indirmeye çalışır ve çevrimdışı düşer.
    session = new_session("u2net")
    model_info = {"repo": repo, "subfolder": subfolder, "revision": snapshot_revision(ckpt_path)}
    shape = Hunyuan3DShape(pipeline, session, model_info, texture_repo)
    log.info("ağırlıklar yüklendi (%.1f sn); ısınma", time.perf_counter() - started)

    # Isınma: CUDA çekirdekleri ilk istekte değil açılışta derlensin. 2 adımlık sonuçta yüzey
    # çıkmaz; hy3dshape bunu yakalayıp stderr'e traceback basar: ısınmada o çıktı yutulur.
    with torch.inference_mode(), contextlib.redirect_stderr(io.StringIO()):
        pipeline(
            image=warmup_image(),
            num_inference_steps=2,
            generator=torch.Generator().manual_seed(0),
            octree_resolution=64,
            num_chunks=NUM_CHUNKS,
            enable_pbar=False,
        )
    torch.cuda.empty_cache()
    release_ram()
    log.info(
        "model hazır (%.1f sn, VRAM %.1f GB)",
        time.perf_counter() - started,
        torch.cuda.memory_allocated() / 1e9,
    )
    return shape
