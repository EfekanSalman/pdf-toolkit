# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""PDF dönüştürme çekirdeği (arayüzden bağımsız).

PDF -> Word, PDF -> Resim, PDF -> Metin, Resim -> PDF, Word -> PDF.
Her fonksiyon çıktı yolunu (ya da yollarını) döner, hata olursa ConvertError atar.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Optional, Sequence

from errors import explain
import merger
from cancel import Cancelled, checkpoint, discard
import parallel
from i18n import _


# pdf2docx her sayfa için INFO satırı basıyor; sessizleştir.
logging.getLogger().setLevel(logging.WARNING)


class ConvertError(Exception):
    pass


IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".heic", ".heif", ".avif")
HEIC_EXTS = (".heic", ".heif")
WORD_EXTS = (".docx", ".doc", ".rtf", ".odt")
EXCEL_EXTS = (".xlsx", ".xls", ".xlsm", ".ods")
PPT_EXTS = (".pptx", ".ppt", ".pps", ".ppsx", ".odp")


def register_heif():
    """iPhone fotoğrafları (HEIC) için Pillow eklentisi (yüklüyse)."""
    try:
        from pillow_heif import register_heif_opener

        register_heif_opener()
        return True
    except ImportError:
        return False


def unique_path(path: str) -> str:
    """Var olan dosyanın üstüne yazmamak için 'ad (1).uzantı' üretir."""
    p = Path(path)
    if not p.exists():
        return str(p)
    i = 1
    while True:
        cand = p.with_name(f"{p.stem} ({i}){p.suffix}")
        if not cand.exists():
            return str(cand)
        i += 1


def _open_fitz(pdf: str, password: Optional[str]):
    import pymupdf

    try:
        doc = pymupdf.open(pdf)
    except FileNotFoundError as e:
        raise ConvertError(_("'{name}' bulunamadı (taşınmış ya da silinmiş olabilir).").format(name=Path(pdf).name)) from e
    except Exception as e:
        raise ConvertError(explain(e, Path(pdf).name)) from e
    if doc.needs_pass and not doc.authenticate(password or ""):
        doc.close()
        raise merger.PasswordRequired(pdf, wrong=bool(password))
    return doc


def _pages(doc, ranges: Optional[str]) -> list[int]:
    try:
        return merger.parse_ranges(ranges, len(doc))
    except merger.MergeError as e:
        raise ConvertError(str(e)) from e


def _atomic_save(write: Callable[[str], None], out: str) -> str:
    """Önce geçici dosyaya yazar, başarılıysa yerine koyar (yarım dosya kalmaz)."""
    out_dir = os.path.dirname(out) or "."
    if not os.path.isdir(out_dir):
        raise ConvertError(_("Kayıt klasörü bulunamadı: {dir}").format(dir=out_dir))
    out = unique_path(out)
    try:
        fd, tmp = tempfile.mkstemp(suffix=Path(out).suffix + ".tmp", dir=out_dir)
    except OSError as e:
        raise ConvertError(_("'{dir}' klasörüne yazılamadı: {why}").format(dir=out_dir, why=explain(e))) from e
    os.close(fd)
    try:
        write(tmp)
        if os.path.getsize(tmp) == 0:
            raise ConvertError(_("Çıktı boş üretildi."))
        os.replace(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return out


# ---------------- PDF -> Word ----------------
def pdf_to_docx(pdf: str, out_dir: str, password: Optional[str] = None,
                ranges: Optional[str] = None) -> str:
    doc = _open_fitz(pdf, password)
    pages = _pages(doc, ranges)
    doc.close()
    from pdf2docx import Converter

    logging.getLogger().setLevel(logging.WARNING)  # pdf2docx içe aktarılırken INFO'ya çeker
    out = os.path.join(out_dir, Path(pdf).stem + ".docx")

    def write(tmp: str):
        cv = Converter(pdf, password=password or None)
        try:
            cv.convert(tmp, pages=pages)
        except Exception as e:
            raise ConvertError(_("'{name}' Word'e çevrilemedi: {e}").format(name=Path(pdf).name, e=e)) from e
        finally:
            cv.close()

    return _atomic_save(write, out)


# ---------------- PDF -> Resim ----------------
def _render_parallel(pdf, password, plan, dpi) -> bool:
    """Sayfaları çok işlemcili resme çevirir; yapılamadıysa False (sırayla yapılır)."""
    if not parallel.usable(len(plan)):
        return False
    try:
        jobs = [(pdf, password, part, dpi) for part in parallel.chunks(plan)]
        for _done in parallel.map_ordered(parallel.render_pages, jobs):
            pass
        return True
    except parallel.BrokenProcessPool:
        parallel.reset()
        return False

def pdf_to_images(pdf: str, out_dir: str, fmt: str = "png", dpi: int = 150,
                  password: Optional[str] = None, ranges: Optional[str] = None) -> list[str]:
    fmt = fmt.lower().lstrip(".")
    if fmt == "jpeg":
        fmt = "jpg"
    doc = _open_fitz(pdf, password)
    try:
        pages = _pages(doc, ranges)
        width = max(3, len(str(len(doc))))
        # Çok sayfalıysa kendi alt klasörüne koy, dağınıklık olmasın.
        target = out_dir
        if len(pages) > 1:
            target = unique_path(os.path.join(out_dir, Path(pdf).stem + _("_sayfalar")))
            os.makedirs(target)
        plan = []  # (sayfa, çıktı yolu); adlar burada, sırayla belirlenir
        for idx in pages:
            name = _("{stem}_sayfa{num}").format(stem=Path(pdf).stem, num=f"{idx + 1:0{width}d}")
            plan.append((idx, unique_path(os.path.join(target, f"{name}.{fmt}"))))
        outs = [o for _i, o in plan]
        try:
            if not _render_parallel(pdf, password, plan, dpi):
                for idx, out in plan:
                    checkpoint()
                    parallel.save_pixmap(doc[idx].get_pixmap(dpi=dpi, alpha=False), out)
        except Cancelled:
            discard(outs, target if target != out_dir else None)
            raise
        return outs
    finally:
        doc.close()


# ---------------- PDF -> Metin ----------------
def pdf_to_text(pdf: str, out_dir: str, password: Optional[str] = None,
                ranges: Optional[str] = None) -> str:
    doc = _open_fitz(pdf, password)
    try:
        pages = _pages(doc, ranges)
        chunks = []
        for i in pages:
            checkpoint()
            chunks.append(doc[i].get_text("text"))
    finally:
        doc.close()
    text = "\n\n".join(_("--- Sayfa {n} ---").format(n=i + 1) + "\n" + t for i, t in zip(pages, chunks))
    if not "".join(chunks).strip():
        raise ConvertError(
            _("'{name}' içinde metin yok (taranmış/resim PDF olabilir; OCR gerekir).").format(
                name=Path(pdf).name)
        )

    def write(tmp: str):
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)

    return _atomic_save(write, os.path.join(out_dir, Path(pdf).stem + ".txt"))


# ---------------- Resim -> PDF ----------------
def images_to_pdf(images: Sequence[str], out_pdf: str) -> str:
    import pymupdf

    if not images:
        raise ConvertError(_("Resim yok."))
    result = pymupdf.open()

    def write(tmp: str):
        for img in images:
            checkpoint()
            try:
                try:
                    with pymupdf.open(img) as idoc:
                        data = idoc.convert_to_pdf()
                except Exception:
                    data = _pil_to_pdf_bytes(img)  # HEIC / AVIF vb.
                with pymupdf.open("pdf", data) as pdoc:
                    result.insert_pdf(pdoc)
            except Exception as e:
                raise ConvertError(_("'{name}' eklenemedi: {e}").format(name=Path(img).name, e=e)) from e
        result.save(tmp, garbage=3, deflate=True)

    try:
        return _atomic_save(write, out_pdf)
    finally:
        result.close()


def _pil_to_pdf_bytes(img: str) -> bytes:
    import io

    import pymupdf
    from PIL import Image, ImageOps

    register_heif()
    with Image.open(img) as im:
        im = ImageOps.exif_transpose(im)
        im = im.convert("RGB")
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=92)
    with pymupdf.open(stream=buf.getvalue(), filetype="jpeg") as idoc:
        return idoc.convert_to_pdf()


# ---------------- HEIC -> JPG ----------------
def heic_to_jpg(path: str, out_dir: str, quality: int = 92) -> str:
    from PIL import Image, ImageOps

    if not register_heif():
        raise ConvertError(_("HEIC desteği için: python -m pip install pillow-heif"))
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            icc = im.info.get("icc_profile")
    except Exception as e:
        raise ConvertError(_("'{name}' açılamadı: {e}").format(name=Path(path).name, e=e)) from e

    def write(tmp: str):
        im.save(tmp, "JPEG", quality=quality, optimize=True, progressive=True,
                **({"icc_profile": icc} if icc else {}))

    return _atomic_save(write, os.path.join(out_dir, Path(path).stem + ".jpg"))


# ---------------- Excel / PowerPoint -> PDF ----------------
def _com_app_exists(progid: str) -> bool:
    try:
        import winreg

        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, progid))
        return True
    except Exception:
        return False


def office_available(kind: str) -> bool:
    """kind: 'excel' | 'ppt' | 'word'"""
    if _find_soffice():
        return True
    return _com_app_exists({"excel": "Excel.Application", "ppt": "PowerPoint.Application",
                            "word": "Word.Application"}[kind])


def office_to_pdf(path: str, out_dir: str) -> str:
    """Excel / PowerPoint / Word dosyasını PDF'e çevirir (LibreOffice ya da Microsoft Office ile)."""
    ext = Path(path).suffix.lower()
    if ext in WORD_EXTS:
        return docx_to_pdf(path, out_dir)
    kind = "excel" if ext in EXCEL_EXTS else "ppt" if ext in PPT_EXTS else None
    if kind is None:
        raise ConvertError(_("Desteklenmeyen dosya: {name}").format(name=Path(path).name))
    out = unique_path(os.path.join(out_dir, Path(path).stem + ".pdf"))
    soffice = _find_soffice()

    def write(tmp: str):
        with tempfile.TemporaryDirectory() as td:
            produced = os.path.join(td, Path(path).stem + ".pdf")
            if soffice:
                r = subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", td, path],
                                   capture_output=True, text=True, timeout=300)
                if not os.path.exists(produced):
                    raise ConvertError(_("LibreOffice çeviremedi: {err}").format(err=r.stderr or r.stdout))
            else:
                _office_com(kind, os.path.abspath(path), produced)
            shutil.move(produced, tmp)

    return _atomic_save(write, out)


def _office_com(kind: str, src: str, produced: str):
    try:
        import pythoncom
        import win32com.client
    except ImportError as e:
        raise ConvertError(_("Microsoft Office ya da LibreOffice gerekli.")) from e
    pythoncom.CoInitialize()
    app = None
    try:
        if kind == "excel":
            app = win32com.client.DispatchEx("Excel.Application")
            app.Visible = False
            app.DisplayAlerts = False
            wb = app.Workbooks.Open(src, ReadOnly=True)
            try:
                wb.ExportAsFixedFormat(0, produced)  # 0 = PDF
            finally:
                wb.Close(False)
        else:
            app = win32com.client.DispatchEx("PowerPoint.Application")
            pres = app.Presentations.Open(src, True, False, False)  # ReadOnly, Untitled, WithWindow
            try:
                pres.SaveAs(produced, 32)  # 32 = PDF
            finally:
                pres.Close()
        if not os.path.exists(produced):
            raise ConvertError(_("Office PDF üretemedi."))
    except ConvertError:
        raise
    except Exception as e:
        name = "Excel" if kind == "excel" else "PowerPoint"
        raise ConvertError(_("{app} → PDF çevrilemedi: {err}").format(
            app=name, err=f"{type(e).__name__}: {e}")) from e
    finally:
        if app is not None:
            try:
                app.Quit()
            except Exception:
                pass
        pythoncom.CoUninitialize()


# ---------------- Word -> PDF ----------------
def _find_soffice() -> Optional[str]:
    p = shutil.which("soffice")
    if p:
        return p
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if base:
            cand = os.path.join(base, "LibreOffice", "program", "soffice.exe")
            if os.path.exists(cand):
                return cand
    return None


def word_available() -> bool:
    if _find_soffice():
        return True
    try:
        import winreg

        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Word.Application"))
        return True
    except Exception:
        return False


def docx_to_pdf(doc: str, out_dir: str) -> str:
    out = unique_path(os.path.join(out_dir, Path(doc).stem + ".pdf"))
    soffice = _find_soffice()

    def write(tmp: str):
        if soffice:
            with tempfile.TemporaryDirectory() as td:
                r = subprocess.run(
                    [soffice, "--headless", "--convert-to", "pdf", "--outdir", td, doc],
                    capture_output=True, text=True, timeout=300,
                )
                produced = os.path.join(td, Path(doc).stem + ".pdf")
                if not os.path.exists(produced):
                    raise ConvertError(_("LibreOffice çeviremedi: {err}").format(err=r.stderr or r.stdout))
                shutil.move(produced, tmp)
        else:
            # Word COM, çalıştığı iş parçacığında başlatılmalı (arayüz thread'i değil).
            try:
                import pythoncom

                pythoncom.CoInitialize()
            except ImportError:
                pythoncom = None
            try:
                from docx2pdf import convert

                # docx2pdf, ".pdf" ile bitmeyen çıktı yolunu klasör sanır:
                # geçici klasörde .pdf adıyla üretip taşıyoruz.
                with tempfile.TemporaryDirectory() as td:
                    produced = os.path.join(td, Path(doc).stem + ".pdf")
                    convert(os.path.abspath(doc), produced)
                    if not os.path.exists(produced):
                        raise ConvertError(_("Word PDF üretemedi."))
                    shutil.move(produced, tmp)
            except ConvertError:
                raise
            except Exception as e:
                raise ConvertError(
                    _("Word → PDF çevrilemedi (Microsoft Word veya LibreOffice kurulu olmalı). {err}").format(
                        err=f"{type(e).__name__}: {e}")
                ) from e
            finally:
                if pythoncom:
                    pythoncom.CoUninitialize()

    return _atomic_save(write, out)
