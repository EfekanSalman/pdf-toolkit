# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Görsel küçültme çekirdeği (PNG / JPG / WebP / AVIF): kalite, boyutlandırma ve hedef MB.

Hedef boyut stratejisi (kaliteyi korumak için):
  1) Tam boyutta, kalite tabanının üstünde sığan EN YÜKSEK kaliteyi ara.
  2) Sığmıyorsa kaliteyi tabanda tutup çözünürlüğü azalt (sığan en büyük ölçek).
  3) O ölçekte kalan boşluğa kaliteyi tekrar yükselt.
Kaliteyi dibe vurdurmak yerine biraz küçültüp keskin bırakmak gözle çok daha iyi görünür.
"""
from __future__ import annotations

import io
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PIL import Image, ImageFilter, ImageOps

from converter import ConvertError, _atomic_save, register_heif
from cancel import checkpoint
from i18n import _

register_heif()  # iPhone HEIC fotoğrafları
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".avif", ".heic", ".heif")
FORMATS = {"auto": None, "jpg": "JPEG", "png": "PNG", "webp": "WEBP", "avif": "AVIF"}
EXT = {"jpg": ".jpg", "png": ".png", "webp": ".webp", "avif": ".avif"}
Q_MAX = {"jpg": 95, "webp": 95, "avif": 90}


@dataclass
class ImageResult:
    out: Optional[str]       # None: küçülmedi, dosya yazılmadı
    before: int
    after: int
    size: tuple              # çıktı (genişlik, yükseklik)
    note: str = ""
    quality: Optional[int] = None


def _has_alpha(im: Image.Image) -> bool:
    return im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)


def _normalize(im: Image.Image) -> Image.Image:
    """Üzerinde çalışması kolay modlara (RGB/RGBA/L) çevir."""
    if im.mode in ("RGB", "RGBA", "L"):
        return im
    return im.convert("RGBA" if _has_alpha(im) else "RGB")


def _flatten(im: Image.Image) -> Image.Image:
    """Saydamlığı beyaz zemine yatırıp RGB yapar (JPEG saydamlık desteklemez)."""
    if _has_alpha(im):
        rgba = im.convert("RGBA")
        bg = Image.new("RGB", rgba.size, "white")
        bg.paste(rgba, mask=rgba.getchannel("A"))
        return bg
    return im.convert("RGB")


def _resized(im: Image.Image, scale: float) -> Image.Image:
    """Yüksek kaliteli küçültme + (belirgin küçültmelerde) hafif keskinleştirme."""
    if scale >= 0.999:
        return im
    out = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS)
    if scale < 0.92 and out.mode in ("RGB", "L"):
        out = out.filter(ImageFilter.UnsharpMask(radius=0.7, percent=45, threshold=2))
    return out


def _encode(im: Image.Image, fmt: str, quality: int, reduce_colors: bool = False) -> bytes:
    buf = io.BytesIO()
    icc = im.info.get("icc_profile")
    if fmt == "jpg":
        _flatten(im).save(buf, "JPEG", quality=quality, optimize=True, progressive=True,
                          subsampling=0 if quality >= 90 else 2,  # yüksek kalitede keskin renk
                          **({"icc_profile": icc} if icc else {}))
    elif fmt == "webp":
        im.convert("RGBA" if _has_alpha(im) else "RGB").save(buf, "WEBP", quality=quality, method=6)
    elif fmt == "avif":
        im.convert("RGBA" if _has_alpha(im) else "RGB").save(buf, "AVIF", quality=quality, speed=6)
    else:  # png (kayıpsız; reduce_colors ile 256 renge indirilir)
        img = im
        if reduce_colors:
            if _has_alpha(im):
                img = im.convert("RGBA").quantize(256, method=Image.Quantize.FASTOCTREE)
            else:
                img = im.convert("RGB").quantize(256, method=Image.Quantize.MEDIANCUT,
                                                 dither=Image.Dither.FLOYDSTEINBERG)
        img.save(buf, "PNG", optimize=True, compress_level=9)
    return buf.getvalue()


def _search_quality(im, fmt, q_lo, q_hi, target) -> Optional[tuple[bytes, int]]:
    """[q_lo, q_hi] içinde hedefe sığan en yüksek kalite (yoksa None)."""
    best = None
    lo, hi = q_lo, q_hi
    while lo <= hi:
        mid = (lo + hi) // 2
        d = _encode(im, fmt, mid)
        if len(d) <= target:
            best, lo = (d, mid), mid + 1
        else:
            hi = mid - 1
    return best


def _fit_lossy(im, fmt, q_floor, target, keep_resolution=False):
    """Yukarıdaki 3 adımlı strateji. (veri, görüntü, kalite, hedefe_ulaşıldı_mı) döner.

    keep_resolution: çözünürlük korunur, kalite 30'a kadar düşebilir; ancak o da yetmezse
    (son çare) boyut küçültülür.
    """
    if keep_resolution:
        q_floor = min(q_floor, 30)
    q_hi = max(Q_MAX[fmt], q_floor)
    hit = _search_quality(im, fmt, q_floor, q_hi, target)
    if hit:
        return hit[0], im, hit[1], True
    lo, hi, best = 0.05, 1.0, None
    for _step in range(9):
        checkpoint()
        mid = (lo + hi) / 2
        img = _resized(im, mid)
        d = _encode(img, fmt, q_floor)
        if len(d) <= target:
            best, lo = (img, d), mid
        else:
            hi = mid
    if best is None:
        img = _resized(im, 0.05)
        return _encode(img, fmt, q_floor), img, q_floor, False
    img, d = best
    hit = _search_quality(img, fmt, q_floor, q_hi, target)
    return (hit[0], img, hit[1], True) if hit else (d, img, q_floor, True)


def _fit_png(im, target, reduce_colors, allow_scale=True):
    """PNG: kayıpsız → renk azaltma → (izin varsa) ölçek. (veri, görüntü, hedefe_ulaşıldı_mı)."""
    d = _encode(im, "png", 0, reduce_colors)
    if not target or len(d) <= target:
        return d, im, True
    if not reduce_colors:
        d2 = _encode(im, "png", 0, True)
        if len(d2) <= target:
            return d2, im, True
    if not allow_scale:
        return d, im, False
    lo, hi, best = 0.05, 1.0, None
    for _step in range(9):
        checkpoint()
        mid = (lo + hi) / 2
        img = _resized(im, mid)
        dd = _encode(img, "png", 0, True)
        if len(dd) <= target:
            best, lo = (img, dd), mid
        else:
            hi = mid
    if best:
        return best[1], best[0], True
    return d, im, False


def _pick_format(fmt: str, src_ext: str, im: Image.Image) -> str:
    if fmt != "auto":
        return fmt
    return {".jpg": "jpg", ".jpeg": "jpg", ".png": "png", ".webp": "webp", ".avif": "avif"}.get(
        src_ext, "png" if _has_alpha(im) else "jpg")  # bmp / tif / gif


def compress_image(path: str, out_dir: str, fmt: str = "auto", quality: int = 82,
                   max_side: int = 0, target_bytes: int = 0,
                   reduce_colors: bool = False, keep_resolution: bool = False) -> ImageResult:
    """fmt: auto|jpg|png|webp|avif. max_side: en uzun kenar px (0 = olduğu gibi).

    quality: hedef YOKSA doğrudan kalite; hedef VARSA kalite TABANI (altına inilmez,
    sığmazsa önce çözünürlük azaltılır). target_bytes: hedef dosya boyutu (0 = yok).
    keep_resolution: hedefte çözünürlüğü koru, bunun yerine kaliteyi (30'a kadar) düşür.
    """
    if fmt not in FORMATS:
        raise ConvertError(_("Bilinmeyen biçim: {fmt}").format(fmt=fmt))
    before = os.path.getsize(path)
    try:
        im = Image.open(path)
        if getattr(im, "n_frames", 1) > 1 and Path(path).suffix.lower() == ".gif":
            raise ConvertError(_("'{name}' animasyonlu GIF; desteklenmiyor.").format(name=Path(path).name))
        im.load()
    except ConvertError:
        raise
    except Exception as e:
        raise ConvertError(_("'{name}' açılamadı: {e}").format(name=Path(path).name, e=e)) from e
    icc = im.info.get("icc_profile")
    im = _normalize(ImageOps.exif_transpose(im))  # telefon fotoğraflarının yönü korunur
    if icc:
        im.info["icc_profile"] = icc
    src_ext = Path(path).suffix.lower()
    f = _pick_format(fmt, src_ext, im)
    orig_size = im.size

    if max_side and max(im.size) > max_side:
        im = _resized(im, max_side / max(im.size))

    note, used_q, final = "", None, im
    if f == "png":
        if target_bytes:
            auto = fmt == "auto"
            data, final, ok = _fit_png(im, target_bytes, reduce_colors, allow_scale=not auto)
            if not ok and auto:
                # PNG hedefe sığmıyor (fotoğraf gibi): 256 renge ezmek ya da çözünürlüğü
                # düşürmek yerine WebP'ye geç; tam çözünürlükte çok daha iyi görünür.
                f = "webp"
            elif not ok:
                note = _("hedef boyuta ulaşılamadı")
            elif final.size != im.size:
                note = _("hedef için küçültüldü")
        else:
            data = _encode(im, "png", 0, reduce_colors)
    if f != "png":
        if target_bytes:
            data, final, used_q, ok = _fit_lossy(im, f, quality, target_bytes, keep_resolution)
            if not ok:
                note = _("hedef boyuta ulaşılamadı")
            if fmt == "auto" and src_ext == ".png":
                note = (note + "; " if note else "") + _("PNG hedefe sığmadığı için WebP'ye çevrildi")
            if final.size != im.size and ok:
                note = (note + "; " if note else "") + _("hedef için küçültüldü")
        else:
            used_q = min(quality, Q_MAX[f])
            data = _encode(im, f, used_q)

    resized = final.size != orig_size
    src_form = {".jpeg": "jpg", ".jpg": "jpg", ".png": "png", ".webp": "webp", ".avif": "avif"}.get(src_ext)
    if len(data) >= before and not resized and f == src_form:
        return ImageResult(None, before, len(data), final.size, _("zaten küçük/optimize"), used_q)

    out = os.path.join(out_dir, Path(path).stem + _("_kucuk") + EXT[f])

    def write(tmp: str):
        with open(tmp, "wb") as fh:
            fh.write(data)

    out = _atomic_save(write, out)
    return ImageResult(out, before, os.path.getsize(out), final.size, note, used_q)
