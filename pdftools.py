# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""PDF araçları çekirdeği (arayüzden bağımsız): böl, şifre, damga, sıkıştır, OCR, imza.

Her fonksiyon çıktı yol(lar)ını döner; hata olursa converter.ConvertError atar.
Çıktılar önce geçici dosyaya yazılır (yarım/bozuk dosya kalmaz) ve var olan
dosyanın üstüne yazılmaz ("ad (1).pdf").
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import pymupdf
from pypdf import PdfWriter

import merger
from converter import ConvertError, _atomic_save, _open_fitz, _pages, unique_path
from cancel import Cancelled, checkpoint, discard
import parallel
from i18n import _

Say = Optional[Callable[[str], None]]


def _parse(text: str, total: int) -> list[int]:
    try:
        return merger.parse_ranges(text, total)
    except merger.MergeError as e:
        raise ConvertError(str(e)) from e


# =============================================================== BÖL
def _suffix(idx: list[int]) -> str:
    if len(idx) == 1:
        return _("sayfa{n}").format(n=idx[0] + 1)
    if idx == list(range(idx[0], idx[0] + len(idx))):
        return _("sayfa{n}").format(n=f"{idx[0] + 1}-{idx[-1] + 1}")
    return _("sayfalar_{list}").format(
        list="_".join(str(i + 1) for i in idx[:6]) + ("_.." if len(idx) > 6 else ""))


def _write_pages(reader, idx: list[int], out: str) -> str:
    def write(tmp: str):
        w = PdfWriter()
        try:
            w.append(reader, pages=idx, import_outline=False)
            with open(tmp, "wb") as f:
                w.write(f)
        finally:
            w.close()

    return _atomic_save(write, out)


def split_pdf(pdf: str, out_root: str, mode: str, value: str = "",
              password: Optional[str] = None, say: Say = None) -> list[str]:
    """mode: 'each' (her sayfa), 'every' (her N sayfada bir), 'ranges' ('1-3, 4-6'),
    'extract' (seçili sayfaları tek dosyaya)."""
    reader = merger.open_pdf(pdf, password)
    n = len(reader.pages)
    stem = Path(pdf).stem
    value = str(value or "").strip()

    if mode == "each":
        w = max(3, len(str(n)))
        jobs = [(_("sayfa{n}").format(n=f"{i + 1:0{w}d}"), [i]) for i in range(n)]
    elif mode == "every":
        try:
            k = int(value)
        except ValueError:
            raise ConvertError(_("'Her N sayfada bir' için N bir sayı olmalı.")) from None
        if k < 1:
            raise ConvertError(_("N en az 1 olmalı."))
        jobs = [(_suffix(list(range(a, min(a + k, n)))), list(range(a, min(a + k, n))))
                for a in range(0, n, k)]
    elif mode == "ranges":
        tokens = [t.replace(" ", "") for t in value.replace(";", ",").split(",") if t.strip()]
        if not tokens:
            raise ConvertError(_("Aralıkları yazın (örn: 1-3, 4-6, 9)."))
        jobs = []
        for t in tokens:
            idx = _parse(t, n)
            jobs.append((_suffix(idx), idx))
    elif mode == "extract":
        if not value:
            raise ConvertError(_("Çıkarılacak sayfaları yazın (örn: 2, 5-7)."))
        jobs = [(_("secilen"), _parse(value, n))]
    else:
        raise ConvertError(_("Bilinmeyen bölme türü: {mode}").format(mode=mode))

    if len(jobs) == 1:
        target = out_root
    else:
        target = unique_path(os.path.join(out_root, stem + _("_bolunmus")))
        os.makedirs(target)
    outs = []
    try:
        for i, (suffix, idx) in enumerate(jobs):
            checkpoint()
            if say:
                say(_("{name}: parça {i}/{n}").format(name=Path(pdf).name, i=i + 1, n=len(jobs)))
            outs.append(_write_pages(reader, idx, os.path.join(target, f"{stem}_{suffix}.pdf")))
    except Cancelled:
        discard(outs, target if target != out_root else None)  # kendi açtığı klasörü sil
        raise
    return outs


# =============================================================== ŞİFRE
def protect_pdf(pdf: str, out_dir: str, new_password: str,
                password: Optional[str] = None) -> str:
    if not new_password:
        raise ConvertError(_("Şifre boş olamaz."))
    reader = merger.open_pdf(pdf, password)

    def write(tmp: str):
        w = PdfWriter(clone_from=reader)
        try:
            w.encrypt(user_password=new_password, algorithm="AES-256")
            with open(tmp, "wb") as f:
                w.write(f)
        finally:
            w.close()

    return _atomic_save(write, os.path.join(out_dir, Path(pdf).stem + _("_sifreli") + ".pdf"))


def unlock_pdf(pdf: str, out_dir: str, password: Optional[str] = None) -> str:
    reader = merger.open_pdf(pdf, password)  # yanlış şifrede PasswordRequired
    if not reader.is_encrypted:
        raise ConvertError(_("'{name}' zaten şifresiz.").format(name=Path(pdf).name))

    def write(tmp: str):
        w = PdfWriter(clone_from=reader)
        try:
            with open(tmp, "wb") as f:
                w.write(f)
        finally:
            w.close()

    return _atomic_save(write, os.path.join(out_dir, Path(pdf).stem + _("_sifresiz") + ".pdf"))


# =============================================================== SIKIŞTIR
LEVELS = {
    "light": None,  # sadece kayıpsız yapı temizliği, görüntüye dokunmaz
    "medium": dict(dpi_threshold=170, dpi_target=130, quality=70),
    "strong": dict(dpi_threshold=120, dpi_target=90, quality=50),
}


MIN_GAIN = 0.01  # en az %1 küçülmüyorsa yeni dosya bırakılmaz


@dataclass
class CompressResult:
    out: Optional[str]  # None: küçülmedi, dosya yazılmadı
    before: int
    after: int


def compress_pdf(pdf: str, out_dir: str, level: str = "medium",
                 password: Optional[str] = None) -> CompressResult:
    before = os.path.getsize(pdf)
    doc = _open_fitz(pdf, password)
    try:
        opts = LEVELS[level]
        if opts:
            doc.rewrite_images(**opts)

        def write(tmp: str):
            doc.save(tmp, garbage=4, deflate=True, clean=True)

        out = _atomic_save(write, os.path.join(out_dir, Path(pdf).stem + _("_kucuk") + ".pdf"))
    finally:
        doc.close()
    after = os.path.getsize(out)
    if after > before * (1 - MIN_GAIN):  # %1'den az kazanç: dosya yazmaya değmez
        os.remove(out)
        return CompressResult(None, before, after)
    return CompressResult(out, before, after)


# =============================================================== DAMGA
COLORS = {
    _("Gri"): (0.5, 0.5, 0.5), _("Siyah"): (0, 0, 0), _("Kırmızı"): (0.85, 0.1, 0.1),
    _("Mavi"): (0.1, 0.3, 0.85), _("Yeşil"): (0.1, 0.6, 0.2),
}
# Görünen adlar (dile göre); konum mantığı _POS_CODES'tan (aynı sıra) gelir.
POSITIONS = [_("Alt orta"), _("Alt sağ"), _("Alt sol"), _("Üst orta"), _("Üst sağ"), _("Üst sol")]
_POS_CODES = [("bottom", "center"), ("bottom", "right"), ("bottom", "left"),
              ("top", "center"), ("top", "right"), ("top", "left")]


def font_path() -> Optional[str]:
    """Türkçe karakterleri (ğ ş ı İ) destekleyen bir yazı tipi dosyası."""
    win = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for name in ("arial.ttf", "segoeui.ttf", "calibri.ttf", "tahoma.ttf"):
        p = os.path.join(win, name)
        if os.path.exists(p):
            return p
    return None


def _put_text(page, vis_pt, text, font, fontsize, color, opacity, angle=0.0):
    """Sayfada GÖRÜNEN koordinatta (döndürülmüş sayfalar dahil) ortalanmış metin basar.

    angle: görünür sayfada saat yönünün tersine derece.
    """
    tl = font.text_length(text, fontsize)
    # Merkez noktayı içerik uzayına çevir; metni orada yatay ortala, sonra merkez
    # etrafında döndür (sayfa dönüklüğü + istenen açı).
    pivot = pymupdf.Point(*vis_pt) * page.derotation_matrix
    start = pymupdf.Point(pivot.x - tl / 2, pivot.y + fontsize * 0.3)
    # Sayfa R derece dönükse, içerik R kadar ters çevrilerek düzeltilir.
    total = (angle + page.rotation) % 360
    morph = (pivot, pymupdf.Matrix(total)) if total else None
    page.insert_text(
        start, text, fontsize=fontsize, fontname="PDFAraclariF", fontfile=font_path(),
        color=color, fill_opacity=opacity, overlay=True, morph=morph,
    )


def _save_compact(doc, tmp: str):
    """Damgalı dosyada yazı tipi her sayfada tekrar gömülür; alt kümeleyip tekilleştir."""
    try:
        doc.subset_fonts()
    except Exception:
        pass  # fontTools yoksa/sorun olursa tam yazı tipiyle devam
    doc.save(tmp, garbage=4, deflate=True)


def stamp_pdf(pdf: str, out_dir: str, *, watermark: Optional[dict] = None,
              numbers: Optional[dict] = None, ranges: str = "",
              password: Optional[str] = None) -> str:
    """watermark: {text,size,opacity,angle,color}; numbers: {fmt,pos,start,size,color,margin}."""
    if not watermark and not numbers:
        raise ConvertError(_("Filigran ya da sayfa numarasından en az birini seçin."))
    fp = font_path()
    if not fp:
        raise ConvertError(_("Türkçe karakter destekli bir yazı tipi bulunamadı (arial.ttf)."))
    font = pymupdf.Font(fontfile=fp)
    doc = _open_fitz(pdf, password)
    try:
        pages = _pages(doc, ranges)
        total = len(doc)
        for i in pages:
            checkpoint()
            page = doc[i]
            r = page.rect  # görünen (döndürülmüş) dikdörtgen
            if watermark:
                _put_text(page, (r.width / 2, r.height / 2), watermark["text"], font,
                          watermark["size"], COLORS[watermark["color"]], watermark["opacity"],
                          angle=watermark["angle"])
            if numbers:
                label = numbers["fmt"].replace("{n}", str(i + numbers["start"])).replace("{N}", str(total))
                size, mg = numbers["size"], numbers["margin"]
                tl = font.text_length(label, size)
                vert, horiz = _POS_CODES[POSITIONS.index(numbers["pos"])]
                x = {"center": r.width / 2, "right": r.width - mg - tl / 2, "left": mg + tl / 2}[horiz]
                y = r.height - mg if vert == "bottom" else mg + size
                _put_text(page, (x, y - size * 0.3), label, font, size,
                          COLORS[numbers["color"]], 1.0)

        return _atomic_save(lambda tmp: _save_compact(doc, tmp),
                            os.path.join(out_dir, Path(pdf).stem + _("_damgali") + ".pdf"))
    finally:
        doc.close()


# =============================================================== OCR
def tessdata_dir() -> Optional[str]:
    cands = [os.environ.get("TESSDATA_PREFIX"),
             r"C:\Program Files\Tesseract-OCR", r"C:\Program Files (x86)\Tesseract-OCR",
             os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Tesseract-OCR")]
    for c in cands:
        if not c:
            continue
        for d in (c, os.path.join(c, "tessdata")):
            if os.path.isdir(d) and any(f.endswith(".traineddata") for f in os.listdir(d)):
                return d
    return None


def ocr_languages() -> list[str]:
    d = tessdata_dir()
    if not d:
        return []
    return sorted(f[:-12] for f in os.listdir(d) if f.endswith(".traineddata") and f != "osd.traineddata")


def _ocr_parallel(pdf, password, pages, dpi, lang, td, say):
    """Sayfaları birden çok işlemcide OCR'lar (OCR yavaştır: 2 sayfa bile kazandırır).
    Yapılamadıysa None döner."""
    if parallel.workers() < 2 or len(pages) < 2:
        return None
    try:
        out = []
        jobs = [(pdf, password, i, dpi, lang, td) for i in pages]
        for data in parallel.map_ordered(parallel.ocr_page, jobs):
            out.append(data)
            if say:
                say(_("{name}: OCR sayfa {i}/{n}").format(name=Path(pdf).name, i=len(out), n=len(pages)))
        return out
    except parallel.BrokenProcessPool:
        parallel.reset()
        return None


def ocr_pdf(pdf: str, out_dir: str, lang: str = "eng", dpi: int = 300, output: str = "pdf",
            password: Optional[str] = None, ranges: str = "", say: Say = None) -> str:
    """output: 'pdf' (aranabilir PDF), 'docx' (metin odaklı Word), 'txt'."""
    td = tessdata_dir()
    if not td:
        raise ConvertError(
            _("Tesseract dil verisi bulunamadı. Kurulum: winget install UB-Mannheim.TesseractOCR"))
    langs = lang.split("+")
    missing = [l for l in langs if not os.path.exists(os.path.join(td, l + ".traineddata"))]
    if missing:
        raise ConvertError(_("Dil verisi yok: {langs}").format(langs=", ".join(missing)))

    src = _open_fitz(pdf, password)
    result = pymupdf.open()
    try:
        pages = _pages(src, ranges)
        datas = _ocr_parallel(pdf, password, pages, dpi, lang, td, say)
        if datas is None:  # tek süreçte, sırayla
            datas = []
            for k, i in enumerate(pages):
                checkpoint()
                if say:
                    say(_("{name}: OCR sayfa {i}/{n}").format(name=Path(pdf).name, i=k + 1, n=len(pages)))
                datas.append(src[i].get_pixmap(dpi=dpi).pdfocr_tobytes(language=lang, tessdata=td))
        for data in datas:
            with pymupdf.open("pdf", data) as one:
                result.insert_pdf(one)
        stem = Path(pdf).stem
        if output == "pdf":
            def write(tmp: str):
                result.save(tmp, garbage=3, deflate=True)
            return _atomic_save(write, os.path.join(out_dir, stem + "_ocr.pdf"))

        texts = [p.get_text("text").strip() for p in result]
        if not "".join(texts).strip():
            raise ConvertError(_("Sayfalarda okunabilir metin bulunamadı."))
        if output == "txt":
            def write(tmp: str):
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write("\n\n".join(_("--- Sayfa {n} ---").format(n=p + 1) + "\n" + t
                                        for p, t in zip(pages, texts)))
            return _atomic_save(write, os.path.join(out_dir, stem + "_ocr.txt"))

        import docx  # python-docx (pdf2docx ile gelir)

        def write(tmp: str):
            d = docx.Document()
            for j, t in enumerate(texts):
                if j:
                    d.add_page_break()
                for para in [x for x in t.split("\n\n") if x.strip()]:
                    d.add_paragraph(" ".join(para.split("\n")))
            d.save(tmp)
        return _atomic_save(write, os.path.join(out_dir, stem + "_ocr.docx"))
    finally:
        result.close()
        src.close()


# =============================================================== İMZA / GÖRSEL
def render_page_png(pdf: str, page_index: int = 0, width: int = 640,
                    password: Optional[str] = None) -> tuple[bytes, float, float]:
    """Sayfa önizlemesi: (png_bytes, sayfa_genişliği_pt, sayfa_yüksekliği_pt)."""
    doc = _open_fitz(pdf, password)
    try:
        page = doc[page_index]
        z = width / page.rect.width
        pix = page.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False)
        return pix.tobytes("png"), page.rect.width, page.rect.height
    finally:
        doc.close()


def add_image(pdf: str, out_dir: str, image_png: bytes, center: tuple[float, float],
              width_frac: float, pages: str = "", password: Optional[str] = None) -> str:
    """Görsel imza/damga yerleştirir.

    center: görünür sayfada merkez (genişlik/yükseklik oranı, 0-1), width_frac: görsel
    genişliğinin sayfa genişliğine oranı.
    """
    if not image_png:
        raise ConvertError(_("İmza görseli yok."))
    probe = pymupdf.Pixmap(image_png)
    ratio = probe.height / probe.width
    doc = _open_fitz(pdf, password)
    try:
        idx = _pages(doc, pages)
        for i in idx:
            page = doc[i]
            r = page.rect
            w = r.width * width_frac
            h = w * ratio
            cx, cy = center[0] * r.width, center[1] * r.height
            vis = pymupdf.Rect(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            # Sayfanın içinde kalsın
            dx = max(0, -vis.x0) - max(0, vis.x1 - r.width)
            dy = max(0, -vis.y0) - max(0, vis.y1 - r.height)
            vis = vis + (dx, dy, dx, dy)
            rect = (vis.quad * page.derotation_matrix).rect
            page.insert_image(rect, stream=image_png, rotate=page.rotation, overlay=True)

        return _atomic_save(lambda tmp: doc.save(tmp, garbage=4, deflate=True),
                            os.path.join(out_dir, Path(pdf).stem + _("_imzali") + ".pdf"))
    finally:
        doc.close()
