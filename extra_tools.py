# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ek araçların çekirdeği (arayüzden bağımsız).

Karartma (sansür), gizli bilgi temizleme (PDF + resim), sayfa düzeni (N-up, kâğıda
sığdır, kırp, kitapçık), karşılaştırma, içerik çıkarma, form doldurma, yer imleri.
Hepsi çıktıyı önce geçici dosyaya yazar ve var olan dosyanın üstüne yazmaz.
"""
from __future__ import annotations

import difflib
import io
import os
import re
import struct
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import pymupdf

from converter import ConvertError, _atomic_save, _open_fitz, _pages, unique_path
from cancel import Cancelled, checkpoint, discard
from i18n import _
from pdftools import font_path

Say = Optional[Callable[[str], None]]


def _save(doc, tmp: str):
    doc.save(tmp, garbage=4, deflate=True, clean=True)


def _out(pdf: str, out_dir: str, suffix: str, ext: str = ".pdf") -> str:
    return os.path.join(out_dir, Path(pdf).stem + suffix + ext)


def _vis_to_unrot(page, rect: pymupdf.Rect) -> pymupdf.Rect:
    """Görünen (döndürülmüş) sayfa koordinatını sayfanın kendi koordinatına çevirir."""
    return (rect * page.derotation_matrix).normalize()


# =============================================================== KARARTMA
def _tc_ok(s: str) -> bool:
    d = [int(c) for c in s]
    if len(d) != 11 or d[0] == 0:
        return False
    if (sum(d[0:9:2]) * 7 - sum(d[1:8:2])) % 10 != d[9]:
        return False
    return sum(d[:10]) % 10 == d[10]


def _luhn(s: str) -> bool:
    digits = [int(c) for c in s if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    tot = 0
    for i, dg in enumerate(reversed(digits)):
        if i % 2:
            dg *= 2
            if dg > 9:
                dg -= 9
        tot += dg
    return tot % 10 == 0


# anahtar -> (ad, düzenli ifade, doğrulama)
PATTERNS = {
    "tc": (_("TC kimlik no"), re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)"), _tc_ok),
    "iban": ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b"), None),
    "phone": (_("Telefon"), re.compile(
        r"(?<![\d+])(?:\+90[ -]?|0)?\(?[2-5]\d{2}\)?[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}(?!\d)"), None),
    "email": (_("E-posta"), re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), None),
    "card": (_("Kart no"), re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"), _luhn),
}


@dataclass
class RedactResult:
    out: Optional[str]
    count: int
    kinds: Counter = field(default_factory=Counter)
    no_text: bool = False


def redact_pdf(pdf: str, out_dir: str, *, terms: list[str] = (), patterns: list[str] = (),
               areas: Optional[dict] = None, fill: tuple = (0, 0, 0), clean_meta: bool = True,
               password: Optional[str] = None, say: Say = None) -> RedactResult:
    """Metni GERÇEKTEN siler (sadece üstünü örtmez) ve yerine kutu koyar.

    terms: aranacak kelimeler; patterns: PATTERNS anahtarları; areas: {sayfa_indeksi:
    [(x0, y0, x1, y1) görünür sayfa oranları 0-1]} elle seçilen alanlar.
    """
    terms = [t.strip() for t in terms if t and t.strip()]
    areas = areas or {}
    if not terms and not patterns and not areas:
        raise ConvertError(_("Karartılacak bir şey seçilmedi (kelime, kalıp ya da alan)."))
    doc = _open_fitz(pdf, password)
    try:
        kinds: Counter = Counter()
        has_text = False
        for i, page in enumerate(doc):
            checkpoint()
            if say and i % 5 == 0:
                say(_("{name}: sayfa {i}/{n} taranıyor").format(name=Path(pdf).name, i=i + 1, n=len(doc)))
            # Bölünmez boşluk / yumuşak tire gibi karakterler kalıpları kaçırtmasın
            text = page.get_text("text").replace("\xa0", " ").replace("\xad", "-").replace(" ", " ")
            has_text = has_text or bool(text.strip())
            hits: list = []
            for t in terms:
                q = page.search_for(t, quads=True)
                hits += q
                kinds[_("Kelime")] += len(q)
            for key in patterns:
                name, rx, ok = PATTERNS[key]
                found = {m.group(0) for m in rx.finditer(text) if ok is None or ok(m.group(0))}
                for s in found:
                    q = page.search_for(s, quads=True)
                    hits += q
                    kinds[name] += len(q)
            for fr in areas.get(i, []):
                r = page.rect
                vis = pymupdf.Rect(fr[0] * r.width, fr[1] * r.height, fr[2] * r.width, fr[3] * r.height)
                hits.append(_vis_to_unrot(page, vis))
                kinds[_("Elle seçilen alan")] += 1
            for h in hits:
                page.add_redact_annot(h, fill=fill)
            if hits:
                page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
        count = sum(kinds.values())
        if not count:
            return RedactResult(None, 0, kinds, no_text=not has_text)
        # Doğrulama: aranan kelimeler artık bulunmamalı
        for page in doc:
            for t in terms:
                if page.search_for(t):
                    raise ConvertError(_("'{term}' sayfa {page}'de silinemedi; dosya kaydedilmedi.").format(
                        term=t, page=page.number + 1))
        if clean_meta:
            doc.set_metadata({})
            doc.del_xml_metadata()
        out = _atomic_save(lambda tmp: _save(doc, tmp), _out(pdf, out_dir, _("_karartilmis")))
        return RedactResult(out, count, kinds, no_text=not has_text)
    finally:
        doc.close()


# =============================================================== BİLGİ TEMİZLEME
META_FIELDS = {"title": _("Başlık"), "author": _("Yazar"), "subject": _("Konu"),
               "keywords": _("Anahtar kelimeler"), "creator": _("Oluşturan program"),
               "producer": _("Üretici"), "creationDate": _("Oluşturma tarihi"),
               "modDate": _("Değiştirme tarihi")}


def pdf_info(pdf: str, password: Optional[str] = None) -> dict:
    doc = _open_fitz(pdf, password)
    try:
        md = {k: v for k, v in (doc.metadata or {}).items() if k in META_FIELDS and v}
        extra = []
        if doc.get_xml_metadata():
            extra.append(_("XMP"))
        if doc.embfile_count():
            extra.append(_("{n} ekli dosya").format(n=doc.embfile_count()))
        return {"meta": md, "extra": extra}
    finally:
        doc.close()


def clean_pdf(pdf: str, out_dir: str, *, edit: Optional[dict] = None, attachments: bool = False,
              javascript: bool = True, password: Optional[str] = None) -> str:
    """edit None: tüm bilgileri sil. edit dict: yalnızca verilen alanları yaz (boş = sil)."""
    doc = _open_fitz(pdf, password)
    try:
        if edit is None:
            doc.scrub(attached_files=attachments, embedded_files=attachments, clean_pages=False,
                      hidden_text=False, javascript=javascript, metadata=True, redactions=False,
                      remove_links=False, reset_fields=False, reset_responses=False,
                      thumbnails=True, xml_metadata=True)
            doc.set_metadata({})
        else:
            md = dict(doc.metadata or {})
            md.update({k: v for k, v in edit.items()})
            doc.set_metadata({k: v for k, v in md.items() if k in META_FIELDS and v})
            if javascript or attachments:
                doc.scrub(attached_files=attachments, embedded_files=attachments, clean_pages=False,
                          hidden_text=False, javascript=javascript, metadata=False, redactions=False,
                          remove_links=False, reset_fields=False, reset_responses=False,
                          thumbnails=False, xml_metadata=False)
        return _atomic_save(lambda tmp: _save(doc, tmp), _out(pdf, out_dir, _("_temiz")))
    finally:
        doc.close()


# ----- resim (kayıpsız: piksel verisine dokunmadan bilgi bölümleri atılır) -----
_GPS, _ORIENT, _EXIF_IFD = 0x8825, 0x0112, 0x8769


def image_meta_summary(path: str) -> str:
    from PIL import Image

    try:
        im = Image.open(path)
        ex = im.getexif()
    except Exception:
        return "?"
    found = []
    try:
        if ex.get_ifd(_GPS):
            found.append(_("📍 konum"))
    except Exception:
        pass
    if ex.get(0x010F) or ex.get(0x0110):
        found.append(_("kamera"))
    if ex.get(0x0132) or (ex.get_ifd(_EXIF_IFD) or {}).get(0x9003):
        found.append(_("tarih"))
    if any(k for k in im.info if "xmp" in k.lower()) or b"http://ns.adobe.com/xap" in _head(path):
        found.append(_("XMP"))
    if getattr(im, "text", None):
        found.append(_("metin"))
    harmless = {_ORIENT, 0x011A, 0x011B, 0x0128, 0x0213}  # yön, çözünürlük: kişisel değil
    if not found and set(ex.keys()) - harmless:
        found.append(_("EXIF"))
    return ", ".join(found) if found else _("temiz")


def _head(path: str, n: int = 65536) -> bytes:
    with open(path, "rb") as f:
        return f.read(n)


def _jpeg_strip(data: bytes, gps_only: bool) -> bytes:
    from PIL import Image

    if data[:2] != b"\xff\xd8":
        raise ConvertError(_("Geçerli bir JPEG değil."))
    exif = Image.open(io.BytesIO(data)).getexif()
    new_exif = None
    if gps_only:
        if _GPS in exif:
            del exif[_GPS]
        new_exif = exif.tobytes() if len(exif) else None
    elif exif.get(_ORIENT, 1) != 1:
        e = Image.Exif()  # yön bilgisi kalmazsa telefon fotoğrafı yan döner
        e[_ORIENT] = exif[_ORIENT]
        new_exif = e.tobytes()
    out = [b"\xff\xd8"]
    i, put_exif = 2, new_exif is not None
    while i < len(data):
        if data[i] != 0xFF:
            raise ConvertError(_("JPEG yapısı okunamadı."))
        while data[i + 1] == 0xFF:  # dolgu baytları
            i += 1
        marker = data[i + 1]
        if marker == 0xDA:  # görüntü verisi: sonuna kadar aynen kopyala
            out.append(data[i:])
            break
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            out.append(data[i:i + 2])
            i += 2
            continue
        ln = struct.unpack(">H", data[i + 2:i + 4])[0]
        seg = data[i:i + 2 + ln]
        body = seg[4:]
        i += 2 + ln
        keep = marker == 0xE0 or marker == 0xEE or marker < 0xE0 and marker != 0xFE  # JFIF, Adobe, tablolar
        if marker == 0xE2 and body.startswith(b"ICC_PROFILE"):
            keep = True  # renk profili
        if marker == 0xE1 and body.startswith(b"Exif") and put_exif:
            if len(new_exif) + 2 < 65536:
                out.append(b"\xff\xe1" + struct.pack(">H", len(new_exif) + 2) + new_exif)
            put_exif = False
            continue
        if keep:
            if put_exif and marker not in (0xE0,):
                out.append(b"\xff\xe1" + struct.pack(">H", len(new_exif) + 2) + new_exif)
                put_exif = False
            out.append(seg)
    return b"".join(out)


_PNG_DROP = {b"eXIf", b"tEXt", b"zTXt", b"iTXt", b"tIME"}


def _png_strip(data: bytes, gps_only: bool) -> bytes:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ConvertError(_("Geçerli bir PNG değil."))
    out, i = [data[:8]], 8
    while i < len(data):
        ln = struct.unpack(">I", data[i:i + 4])[0]
        typ = data[i + 4:i + 8]
        chunk = data[i:i + 12 + ln]
        i += 12 + ln
        drop = typ in _PNG_DROP
        if gps_only:
            drop = typ == b"eXIf" or (typ == b"iTXt" and chunk[8:].startswith(b"XML:com.adobe.xmp"))
        if not drop:
            out.append(chunk)
        if typ == b"IEND":
            break
    return b"".join(out)


def _webp_strip(data: bytes) -> bytes:
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ConvertError(_("Geçerli bir WebP değil."))
    chunks, i = [], 12
    while i + 8 <= len(data):
        typ = data[i:i + 4]
        ln = struct.unpack("<I", data[i + 4:i + 8])[0]
        chunk = data[i:i + 8 + ln + (ln & 1)]
        i += 8 + ln + (ln & 1)
        if typ in (b"EXIF", b"XMP "):
            continue
        if typ == b"VP8X":
            chunk = bytearray(chunk)
            chunk[8] &= ~(0x08 | 0x04) & 0xFF  # EXIF / XMP bayrakları
            chunk = bytes(chunk)
        chunks.append(chunk)
    body = b"WEBP" + b"".join(chunks)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def strip_image_meta(path: str, out_dir: str, gps_only: bool = False) -> tuple[str, str]:
    """(çıktı, not). JPEG/PNG/WebP'de kayıpsız; resmin kendisine dokunulmaz."""
    from PIL import Image

    ext = Path(path).suffix.lower()
    data = Path(path).read_bytes()
    note = ""
    if ext in (".jpg", ".jpeg"):
        new = _jpeg_strip(data, gps_only)
    elif ext == ".png":
        new = _png_strip(data, gps_only)
    elif ext == ".webp":
        new = _webp_strip(data)
        if gps_only:
            note = _("WebP'de konum ayrı silinemediği için tüm EXIF silindi")
    elif ext in (".tif", ".tiff", ".bmp", ".gif"):
        im = Image.open(path)
        buf = io.BytesIO()
        kw = {"compression": im.info["compression"]} if ext in (".tif", ".tiff") and "compression" in im.info else {}
        im.save(buf, im.format, **kw)
        new = buf.getvalue()
    else:
        raise ConvertError(_("{ext} biçiminde bilgi silme desteklenmiyor. Resim sekmesinden JPG/WebP'ye "
                             "çevirirseniz bilgiler zaten silinir.").format(ext=ext))
    try:
        with Image.open(io.BytesIO(new)) as chk:
            chk.load()  # bozulmadığını doğrula
            if chk.getexif().get_ifd(_GPS):
                raise ConvertError(_("Konum bilgisi silinemedi."))
    except ConvertError:
        raise
    except Exception as e:
        raise ConvertError(_("Temizlenen resim doğrulanamadı: {e}").format(e=e)) from e

    def write(tmp: str):
        Path(tmp).write_bytes(new)

    return _atomic_save(write, _out(path, out_dir, _("_temiz"), ext)), note


# =============================================================== SAYFA DÜZENİ
PAPERS = {"A4": (595.28, 841.89), "A3": (841.89, 1190.55), "A5": (419.53, 595.28),
          "Letter": (612.0, 792.0)}
MM = 72 / 25.4


def _src_pages(pdf, password, ranges):
    doc = _open_fitz(pdf, password)
    return doc, _pages(doc, ranges)


def nup_pdf(pdf: str, out_dir: str, per_sheet: int = 2, paper: str = "A4", ranges: str = "",
            border: bool = False, password: Optional[str] = None) -> str:
    """Bir kâğıda birden çok sayfa (2, 4, 6, 9, 16). Yön ve ızgara en büyük ölçeği verecek şekilde seçilir."""
    grids = {2: (2, 1), 4: (2, 2), 6: (3, 2), 8: (4, 2), 9: (3, 3), 16: (4, 4)}
    if per_sheet not in grids:
        raise ConvertError(_("Sayfa sayısı 2, 4, 6, 8, 9 ya da 16 olmalı."))
    src, idx = _src_pages(pdf, password, ranges)
    out = pymupdf.open()
    try:
        pw, ph = PAPERS[paper]
        r0 = src[idx[0]].rect
        aspect = r0.width / r0.height
        margin, gap = 18, 8
        best = None
        for W, H in ((pw, ph), (ph, pw)):
            for c, r in (grids[per_sheet], grids[per_sheet][::-1]):
                cw, ch = (W - 2 * margin - (c - 1) * gap) / c, (H - 2 * margin - (r - 1) * gap) / r
                scale = min(cw / aspect, ch)  # yüksekliğe göre sığan
                if not best or scale > best[0]:
                    best = (scale, W, H, c, r, cw, ch)
        _scale, W, H, c, r, cw, ch = best
        for k in range(0, len(idx), per_sheet):
            checkpoint()
            sheet = out.new_page(width=W, height=H)
            for j, pno in enumerate(idx[k:k + per_sheet]):
                col, row = j % c, j // c
                x0, y0 = margin + col * (cw + gap), margin + row * (ch + gap)
                cell = pymupdf.Rect(x0, y0, x0 + cw, y0 + ch)
                sheet.show_pdf_page(cell, src, pno)
                if border:
                    sheet.draw_rect(cell, color=(0.75, 0.75, 0.75), width=0.5)
        return _atomic_save(lambda tmp: _save(out, tmp), _out(pdf, out_dir, _("_{n}li").format(n=per_sheet)))
    finally:
        out.close()
        src.close()


def fit_paper_pdf(pdf: str, out_dir: str, paper: str = "A4", margin_mm: float = 0,
                  ranges: str = "", password: Optional[str] = None) -> str:
    """Tüm sayfaları aynı kâğıt boyutuna getirir (oran korunur; yatay sayfa yatay kâğıda)."""
    src, idx = _src_pages(pdf, password, ranges)
    out = pymupdf.open()
    try:
        pw, ph = PAPERS[paper]
        m = margin_mm * MM
        for pno in idx:
            checkpoint()
            r = src[pno].rect
            W, H = (ph, pw) if r.width > r.height else (pw, ph)
            page = out.new_page(width=W, height=H)
            page.show_pdf_page(pymupdf.Rect(m, m, W - m, H - m), src, pno)
        return _atomic_save(lambda tmp: _save(out, tmp), _out(pdf, out_dir, f"_{paper}"))
    finally:
        out.close()
        src.close()


def _content_bbox(page) -> Optional[pymupdf.Rect]:
    """Görünen sayfada beyaz olmayan alanın sınırı (pt)."""
    from PIL import Image, ImageOps

    z = 1.5
    pix = page.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False, colorspace=pymupdf.csGRAY)
    im = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    bb = ImageOps.invert(im).point(lambda v: 255 if v > 14 else 0).getbbox()
    if not bb:
        return None
    return pymupdf.Rect(bb[0] / z, bb[1] / z, bb[2] / z, bb[3] / z)


def crop_pdf(pdf: str, out_dir: str, *, auto: bool = True, margins_mm=(10, 10, 10, 10),
             pad_mm: float = 4, ranges: str = "", password: Optional[str] = None) -> str:
    """auto: beyaz kenarları bulup kırpar (seçili sayfaların ortak alanı, böylece hepsi aynı boyutta).
    değilse margins_mm = (üst, sağ, alt, sol) kadar kırpar."""
    doc = _open_fitz(pdf, password)
    try:
        idx = _pages(doc, ranges)
        if auto:
            # Aynı boyut/yöndeki sayfalar ortak alanla kırpılır (hepsi eşit boyutta kalsın)
            boxes: dict = {}
            for i in idx:
                r = doc[i].rect
                key = (round(r.width), round(r.height))
                bb = _content_bbox(doc[i])
                if bb:
                    boxes[key] = bb if key not in boxes else boxes[key] | bb
            if not boxes:
                raise ConvertError(_("Sayfalar boş görünüyor, kırpılacak içerik bulunamadı."))
            pad = pad_mm * MM
        for i in idx:
            checkpoint()
            page = doc[i]
            r = page.rect
            if auto:
                box = boxes.get((round(r.width), round(r.height)))
                if box is None:
                    continue  # boş sayfa
                vis = pymupdf.Rect(box.x0 - pad, box.y0 - pad, box.x1 + pad, box.y1 + pad) & r
            else:
                t, rg, b, lf = (v * MM for v in margins_mm)
                vis = pymupdf.Rect(lf, t, r.width - rg, r.height - b)
                if vis.is_empty or vis.width < 36 or vis.height < 36:
                    raise ConvertError(_("Kırpma payları sayfadan büyük."))
            un = _vis_to_unrot(page, vis)
            cb = page.cropbox
            page.set_cropbox(pymupdf.Rect(un.x0 + cb.x0, un.y0 + cb.y0, un.x1 + cb.x0, un.y1 + cb.y0) & page.mediabox)
        return _atomic_save(lambda tmp: _save(doc, tmp), _out(pdf, out_dir, _("_kirpilmis")))
    finally:
        doc.close()


def booklet_pdf(pdf: str, out_dir: str, paper: str = "A4", password: Optional[str] = None) -> str:
    """Kitapçık baskısı: kâğıt yatay, her yüzde 2 sayfa. Çift taraflı, kısa kenardan çevirerek yazdırın;
    ortadan katlayınca sayfalar sırayla okunur."""
    src = _open_fitz(pdf, password)
    out = pymupdf.open()
    try:
        n = len(src)
        total = (n + 3) // 4 * 4
        pw, ph = PAPERS[paper]
        W, H = ph, pw  # yatay
        order = []
        for s in range(total // 4):
            order.append((total - 1 - 2 * s, 2 * s))          # ön yüz
            order.append((2 * s + 1, total - 2 - 2 * s))      # arka yüz
        m = 14
        for left, right in order:
            checkpoint()
            sheet = out.new_page(width=W, height=H)
            for k, pno in enumerate((left, right)):
                if pno < n:
                    x0 = k * W / 2
                    sheet.show_pdf_page(pymupdf.Rect(x0 + m, m, x0 + W / 2 - m, H - m), src, pno)
        return _atomic_save(lambda tmp: _save(out, tmp), _out(pdf, out_dir, _("_kitapcik")))
    finally:
        out.close()
        src.close()


# =============================================================== KARŞILAŞTIRMA
@dataclass
class CompareResult:
    out: Optional[str]
    changes: list
    deleted: int
    inserted: int


def _words(doc):
    out = []
    for page in doc:
        checkpoint()
        for w in page.get_text("words", sort=True):
            out.append((page.number, pymupdf.Rect(w[:4]), w[4]))
    return out


def _excerpt(ws) -> str:
    s = " ".join(w[2] for w in ws)
    return s if len(s) <= 70 else s[:67] + "…"


def compare_pdfs(old: str, new: str, out_dir: str, pw_old: Optional[str] = None,
                 pw_new: Optional[str] = None, say: Say = None) -> CompareResult:
    """Kelime bazında karşılaştırır. Rapor PDF: solda eski (silinenler kırmızı), sağda yeni
    (eklenenler yeşil), sayfa sayfa yan yana."""
    a, b = _open_fitz(old, pw_old), _open_fitz(new, pw_new)
    rep = pymupdf.open()
    try:
        if say:
            say(_("Metin okunuyor…"))
        wa, wb = _words(a), _words(b)
        if not wa and not wb:
            raise ConvertError(_("İki dosyada da metin yok (taranmış olabilir; önce OCR uygulayın)."))
        if say:
            say(_("Karşılaştırılıyor ({a} / {b} kelime)…").format(a=len(wa), b=len(wb)))
        sm = difflib.SequenceMatcher(None, [w[2] for w in wa], [w[2] for w in wb], autojunk=False)
        changes, nd, ni = [], 0, 0
        red, green = (0.95, 0.25, 0.25), (0.2, 0.8, 0.35)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            da, db = wa[i1:i2], wb[j1:j2]
            nd += len(da)
            ni += len(db)
            for pno, rect, _w in da:
                a[pno].draw_rect(rect, color=None, fill=red, fill_opacity=0.35, overlay=True)
            for pno, rect, _w in db:
                b[pno].draw_rect(rect, color=None, fill=green, fill_opacity=0.35, overlay=True)
            page = (db[0][0] if db else da[0][0]) + 1
            kind = {"delete": _("Silindi"), "insert": _("Eklendi"), "replace": _("Değişti")}[tag]
            txt = _("Sayfa {page} — {kind}: ").format(page=page, kind=kind)
            if tag == "replace":
                txt += f"“{_excerpt(da)}” → “{_excerpt(db)}”"
            else:
                txt += f"“{_excerpt(da or db)}”"
            changes.append(txt)
        if not changes:
            return CompareResult(None, [], 0, 0)

        fp = font_path()
        m, head = 16, 34
        for i in range(max(len(a), len(b))):
            checkpoint()
            ra = a[i].rect if i < len(a) else None
            rb = b[i].rect if i < len(b) else None
            w1 = ra.width if ra else rb.width
            w2 = rb.width if rb else ra.width
            h = max(r.height for r in (ra, rb) if r)
            page = rep.new_page(width=w1 + w2 + 3 * m, height=h + head + m)
            for k, (doc, r, x0, label) in enumerate(((a, ra, m, _("ESKİ: ") + Path(old).name),
                                                     (b, rb, 2 * m + w1, _("YENİ: ") + Path(new).name))):
                kw = {"fontfile": fp, "fontname": "F0"} if fp else {}
                page.insert_text((x0, 22), _("{label}  •  sayfa {n}").format(label=label, n=i + 1), fontsize=10,
                                 color=(0.6, 0.1, 0.1) if k == 0 else (0.1, 0.45, 0.2), **kw)
                if r is None:
                    page.insert_text((x0 + 10, head + 30), _("(bu sayfa yok)"), fontsize=12,
                                     color=(0.5, 0.5, 0.5), **kw)
                    continue
                box = pymupdf.Rect(x0, head, x0 + r.width, head + r.height)
                page.show_pdf_page(box, doc, i)
                page.draw_rect(box, color=(0.7, 0.7, 0.7), width=0.6)
        out = _atomic_save(lambda tmp: _save(rep, tmp),
                           os.path.join(out_dir, _("{old}_vs_{new}_karsilastirma").format(
                               old=Path(old).stem, new=Path(new).stem) + ".pdf"))
        return CompareResult(out, changes, nd, ni)
    finally:
        rep.close()
        a.close()
        b.close()


# =============================================================== İÇERİK ÇIKAR
def extract_images(pdf: str, out_dir: str, min_px: int = 48, ranges: str = "",
                   password: Optional[str] = None, say: Say = None) -> list[str]:
    """Gömülü resimleri orijinal kalitesiyle çıkarır (yeniden sıkıştırmadan)."""
    doc = _open_fitz(pdf, password)
    try:
        idx = _pages(doc, ranges)
        seen, outs = set(), []
        target = None
        for i in idx:
            checkpoint()
            for img in doc[i].get_images(full=True):
                xref, smask, w, h = img[0], img[1], img[2], img[3]
                if xref in seen or w < min_px or h < min_px:
                    continue
                seen.add(xref)
                if target is None:
                    target = unique_path(os.path.join(out_dir, Path(pdf).stem + _("_resimler")))
                    os.makedirs(target)
                base = os.path.join(target, _("sayfa{page}_resim{num}").format(
                    page=f"{i + 1:03d}", num=f"{len(outs) + 1:03d}"))
                info = doc.extract_image(xref)
                ext = info.get("ext", "png")
                if smask or ext not in ("png", "jpeg", "jpg", "jp2", "jpx", "tiff", "bmp"):
                    pix = pymupdf.Pixmap(doc, xref)
                    if smask:
                        pix = pymupdf.Pixmap(pix, pymupdf.Pixmap(doc, smask))
                    if pix.colorspace and pix.colorspace.n > 3:
                        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                    path = unique_path(base + ".png")
                    pix.save(path)
                else:
                    path = unique_path(base + "." + ("jpg" if ext == "jpeg" else ext))
                    Path(path).write_bytes(info["image"])
                outs.append(path)
                if say and len(outs) % 10 == 0:
                    say(_("{name}: {n} resim çıkarıldı").format(name=Path(pdf).name, n=len(outs)))
        if not outs:
            raise ConvertError(_("'{name}' içinde (en az {px}px) gömülü resim yok.").format(
                name=Path(pdf).name, px=min_px))
        return outs
    except Cancelled:
        discard(outs, target)  # yalnızca bu işlemin açtığı klasör
        raise
    finally:
        doc.close()


def extract_tables(pdf: str, out_dir: str, ranges: str = "", password: Optional[str] = None,
                   say: Say = None) -> tuple[str, int]:
    """Tabloları bulup Excel'e yazar: her tablo ayrı sayfa (sheet). (xlsx yolu, tablo sayısı)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    doc = _open_fitz(pdf, password)
    try:
        wb = Workbook()
        wb.remove(wb.active)
        n = 0
        for i in _pages(doc, ranges):
            checkpoint()
            if say:
                say(_("{name}: tablo aranıyor, sayfa {n}").format(name=Path(pdf).name, n=i + 1))
            for k, t in enumerate(doc[i].find_tables().tables, 1):
                rows = t.extract()
                if not rows or len(rows) < 2 and len(rows[0]) < 2:
                    continue
                n += 1
                ws = wb.create_sheet(_("S{page}_T{n}").format(page=i + 1, n=k)[:31])
                for row in rows:
                    ws.append([_num(c) for c in row])
                for c in ws[1]:
                    c.font = Font(bold=True)
                for col in ws.columns:
                    width = max((len(str(c.value)) for c in col if c.value is not None), default=6)
                    ws.column_dimensions[col[0].column_letter].width = min(max(width + 2, 8), 60)
        if not n:
            raise ConvertError(_("'{name}' içinde tablo bulunamadı "
                                 "(taranmış PDF'lerde önce OCR gerekir).").format(name=Path(pdf).name))

        def write(tmp: str):
            wb.save(tmp)

        return _atomic_save(write, _out(pdf, out_dir, _("_tablolar"), ".xlsx")), n
    finally:
        doc.close()


def _num(v):
    """'1.234,56' gibi sayıları Excel'de sayı olarak tut."""
    if v is None:
        return None
    s = str(v).strip()
    t = s.replace(" ", "")
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?|-?\d+,\d+", t):
        t = t.replace(".", "").replace(",", ".")
    elif not re.fullmatch(r"-?\d+(\.\d+)?", t):
        return s
    try:
        f = float(t)
        return int(f) if f.is_integer() and "." not in t else f
    except ValueError:
        return s


def extract_attachments(pdf: str, out_dir: str, password: Optional[str] = None) -> list[str]:
    doc = _open_fitz(pdf, password)
    try:
        if not doc.embfile_count():
            raise ConvertError(_("'{name}' içinde ekli dosya yok.").format(name=Path(pdf).name))
        target = unique_path(os.path.join(out_dir, Path(pdf).stem + _("_ekler")))
        os.makedirs(target)
        outs = []
        for name in doc.embfile_names():
            fn = os.path.basename(doc.embfile_info(name).get("filename") or name) or _("ek")
            path = unique_path(os.path.join(target, fn))
            Path(path).write_bytes(doc.embfile_get(name))
            outs.append(path)
        return outs
    finally:
        doc.close()


# =============================================================== FORM
FIELD_TYPES = {pymupdf.PDF_WIDGET_TYPE_TEXT: "text", pymupdf.PDF_WIDGET_TYPE_CHECKBOX: "check",
               pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON: "radio", pymupdf.PDF_WIDGET_TYPE_COMBOBOX: "combo",
               pymupdf.PDF_WIDGET_TYPE_LISTBOX: "list"}


def read_form(pdf: str, password: Optional[str] = None) -> list[dict]:
    """Doldurulabilir alanlar (ada göre gruplu, sayfa sırasıyla)."""
    doc = _open_fitz(pdf, password)
    try:
        fields: dict[str, dict] = {}
        for page in doc:
            for w in page.widgets():
                kind = FIELD_TYPES.get(w.field_type)
                if not kind or not w.field_name:
                    continue
                f = fields.setdefault(w.field_name, {
                    "name": w.field_name, "type": kind, "label": (w.field_label or "").strip(),
                    "page": page.number + 1, "value": "", "choices": [],
                    "readonly": bool(w.field_flags & 1)})
                if kind == "radio":
                    on = w.on_state()
                    if on and on not in f["choices"]:
                        f["choices"].append(on)
                    if w.field_value not in (None, "", "Off", False) and w.field_value in (on, True):
                        f["value"] = on
                elif kind == "check":
                    f["value"] = w.field_value not in (None, "", "Off", False)
                elif kind in ("combo", "list"):
                    f["choices"] = [c if isinstance(c, str) else c[0] for c in (w.choice_values or [])]
                    v = w.field_value
                    f["value"] = v[0] if isinstance(v, list) and v else (v or "")
                else:
                    f["value"] = w.field_value or ""
        return list(fields.values())
    finally:
        doc.close()


def fill_form(pdf: str, out_dir: str, values: dict, flatten: bool = False,
              password: Optional[str] = None) -> str:
    """values: {alan_adı: değer}. flatten: alanları sabitler (artık düzenlenemez, her yerde aynı görünür)."""
    doc = _open_fitz(pdf, password)
    try:
        for page in doc:
            for w in page.widgets():
                if w.field_name not in values:
                    continue
                v = values[w.field_name]
                kind = FIELD_TYPES.get(w.field_type)
                if kind == "check":
                    w.field_value = bool(v)
                elif kind == "radio":
                    w.field_value = (w.on_state() == v)
                elif kind is None:
                    continue
                else:
                    w.field_value = "" if v is None else str(v)
                w.update()
        if flatten:
            doc.bake(annots=False, widgets=True)
        return _atomic_save(lambda tmp: _save(doc, tmp), _out(pdf, out_dir, _("_doldurulmus")))
    finally:
        doc.close()


# =============================================================== YER İMLERİ
def read_toc(pdf: str, password: Optional[str] = None) -> tuple[list, int]:
    doc = _open_fitz(pdf, password)
    try:
        return [list(t[:3]) for t in doc.get_toc(simple=True)], len(doc)
    finally:
        doc.close()


def guess_toc(pdf: str, password: Optional[str] = None, levels: int = 3) -> list:
    """Yazı boyutuna göre başlıkları tahmin eder (gövde metninden belirgin büyük satırlar)."""
    doc = _open_fitz(pdf, password)
    try:
        lines, sizes = [], Counter()
        for page in doc:
            checkpoint()
            for b in page.get_text("dict")["blocks"]:
                for ln in b.get("lines", []):
                    spans = [s for s in ln["spans"] if s["text"].strip()]
                    if not spans:
                        continue
                    text = " ".join(" ".join(s["text"].replace("\xa0", " ").split()) for s in spans)
                    size = round(max(s["size"] for s in spans) * 2) / 2
                    bold = all(s["flags"] & 16 for s in spans)
                    sizes[size] += len(text)
                    lines.append((page.number + 1, size, bold, text))
        if not sizes:
            raise ConvertError(_("Metin yok; başlık bulunamadı (taranmış PDF'te önce OCR)."))
        body = sizes.most_common(1)[0][0]
        heads = sorted({s for _a, s, _b, _c in lines if s >= body * 1.15}, reverse=True)[:levels]
        lvl = {s: k + 1 for k, s in enumerate(heads)}
        toc, last = [], None
        for pno, size, bold, text in lines:
            if size in lvl and 2 <= len(text) <= 120 and not text.replace(".", "").isdigit():
                L = lvl[size]
                if toc and last == (pno, L):  # aynı başlığın ikinci satırı
                    toc[-1][1] = (toc[-1][1] + " " + text)[:150]
                    continue
                L = min(L, (toc[-1][0] + 1) if toc else 1)
                toc.append([L, text, pno])
                last = (pno, L)
            else:
                last = None
        if not toc:
            raise ConvertError(_("Belirgin başlık bulunamadı (tüm yazılar aynı boyutta)."))
        return toc[:500]
    finally:
        doc.close()


def write_toc(pdf: str, out_dir: str, toc: list, password: Optional[str] = None) -> str:
    doc = _open_fitz(pdf, password)
    try:
        clean = []
        for lvl, title, page in toc:
            lvl = max(1, min(int(lvl), (clean[-1][0] + 1) if clean else 1))
            clean.append([lvl, str(title).strip() or _("(başlıksız)"), max(1, min(int(page), len(doc)))])
        doc.set_toc(clean)
        return _atomic_save(lambda tmp: _save(doc, tmp), _out(pdf, out_dir, _("_yerimli")))
    finally:
        doc.close()
