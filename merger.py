# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""PDF birleştirme çekirdeği (arayüzden bağımsız).

Sayfalar yeniden render edilmez ya da görüntüye çevrilmez; pypdf sayfa
nesnelerini olduğu gibi yeni dosyaya taşır. Bu yüzden metin, vektör, yazı tipi,
bağlantı ve yer imleri korunur.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Callable, Optional, Sequence

from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError

from errors import explain
from cancel import Cancelled, checkpoint, discard
from i18n import _


class PasswordRequired(Exception):
    """Şifreli PDF için şifre gerekli ya da yanlış."""

    def __init__(self, path: str, wrong: bool = False):
        name = Path(path).name
        super().__init__(_("'{name}' için parola yanlış.").format(name=name) if wrong
                         else _("'{name}' şifreli: parola gerekli.").format(name=name))
        self.path = path
        self.wrong = wrong  # True: bir parola girildi ama tutmadı


class MergeError(Exception):
    pass


def open_pdf(path: str, password: Optional[str] = None) -> PdfReader:
    """PDF'i açar; şifreliyse çözer. Başarısızsa PasswordRequired/MergeError."""
    try:
        reader = PdfReader(path)
    except FileNotFoundError as e:
        raise MergeError(_("'{name}' bulunamadı (taşınmış ya da silinmiş olabilir).").format(name=Path(path).name)) from e
    except Exception as e:  # pypdf bozuk dosyalarda çok çeşitli hatalar atar
        raise MergeError(explain(e, Path(path).name)) from e
    if reader.is_encrypted:
        # Boş kullanıcı şifresiyle açılanlar da olur.
        if not reader.decrypt(password or ""):
            raise PasswordRequired(path, wrong=bool(password))
    return reader


def page_count(path: str, password: Optional[str] = None) -> int:
    return len(open_pdf(path, password).pages)


def parse_ranges(text: Optional[str], total: int) -> list[int]:
    """'1-3, 5, 8-' gibi metni 0 tabanlı sayfa indekslerine çevirir.

    Boş metin = tüm sayfalar. 'a-' sondan sona, '-b' baştan b'ye. Ters aralık
    (5-2) sayfaları ters sırada alır. Hatalıysa MergeError.
    """
    text = (text or "").strip()
    if not text:
        return list(range(total))
    out: list[int] = []
    for tok in text.replace(";", ",").replace(" ", ",").split(","):
        tok = tok.strip()
        if not tok:
            continue
        try:
            if "-" in tok:
                a, b = tok.split("-", 1)
                start = int(a) if a.strip() else 1
                end = int(b) if b.strip() else total
            else:
                start = end = int(tok)
        except ValueError:
            raise MergeError(_("Geçersiz sayfa ifadesi: '{tok}'").format(tok=tok))
        if not (1 <= start <= total and 1 <= end <= total):
            raise MergeError(_("'{tok}' geçersiz: bu dosyada 1-{total} arası sayfa var.").format(tok=tok, total=total))
        step = 1 if start <= end else -1
        out.extend(range(start - 1, end - 1 + step, step))
    if not out:
        raise MergeError(_("Sayfa seçimi boş."))
    return out


def merge_pdfs(
    items: Sequence,
    output: str,
    passwords: Optional[dict[str, str]] = None,
    bookmark_per_file: bool = False,
    progress: Optional[Callable[[int, int], None]] = None,
) -> int:
    """items sırasıyla birleştirip output'a yazar. Toplam sayfa sayısını döner.

    items: yol ya da (yol, sayfa_aralığı) öğeleri; aralık boşsa tüm sayfalar.

    Güvenlik: çıktı önce geçici dosyaya yazılır, doğrulanır, sonra yerine
    taşınır. Hata olursa mevcut dosya bozulmaz.
    """
    passwords = passwords or {}
    norm = [(it, None) if isinstance(it, str) else (it[0], it[1]) for it in items]
    if not norm:
        raise MergeError(_("Önce PDF ekleyin."))

    out_abs = os.path.normcase(os.path.abspath(output))
    for p, _rng in norm:
        if os.path.normcase(os.path.abspath(p)) == out_abs:
            raise MergeError(
                _("Çıktı dosyası, birleştirilen dosyalardan biriyle aynı olamaz.")
            )

    writer = PdfWriter()
    expected_pages = 0
    total = len(norm)

    for i, (p, rng) in enumerate(norm):
        checkpoint()
        reader = open_pdf(p, passwords.get(p))
        idx = parse_ranges(rng, len(reader.pages))
        expected_pages += len(idx)
        try:
            writer.append(
                reader,
                outline_item=Path(p).stem if bookmark_per_file else None,
                pages=None if not (rng or "").strip() else idx,
                import_outline=True,
            )
        except Exception as e:  # pypdf çeşitli iç hatalar atabilir
            raise MergeError(_("'{name}' eklenemedi: {why}").format(name=Path(p).name, why=explain(e))) from e
        if progress:
            progress(i + 1, total)

    checkpoint()
    out_dir = os.path.dirname(os.path.abspath(output)) or "."
    if not os.path.isdir(out_dir):
        raise MergeError(_("Kayıt klasörü bulunamadı: {dir}").format(dir=out_dir))
    try:
        fd, tmp = tempfile.mkstemp(suffix=".pdf.tmp", dir=out_dir)
    except OSError as e:
        raise MergeError(_("'{dir}' klasörüne yazılamadı: {why}").format(dir=out_dir, why=explain(e))) from e
    try:
        with os.fdopen(fd, "wb") as f:
            writer.write(f)
        # Doğrulama: yazılan dosya açılıyor ve sayfa sayısı tutuyor mu?
        check = PdfReader(tmp)
        if len(check.pages) != expected_pages:
            raise MergeError(
                _("Doğrulama başarısız: beklenen {expected} sayfa, yazılan {written}.").format(
                    expected=expected_pages, written=len(check.pages))
            )
        os.replace(tmp, output)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    finally:
        writer.close()

    return expected_pages
