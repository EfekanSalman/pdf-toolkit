# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Hataları kullanıcının anlayacağı dile çevirir.

Kütüphane hataları (pypdf, PyMuPDF, işletim sistemi) ham haliyle gösterilmez:
`explain(e)` ne olduğunu ve mümkünse ne yapılacağını söyleyen kısa bir metin döner.
"""
from __future__ import annotations

import errno
from pathlib import Path

from i18n import _


def is_corrupt(exc: BaseException) -> bool:
    """PDF'in bozuk ya da PDF olmadığını gösteren kütüphane hataları."""
    name = type(exc).__name__
    if name.startswith("Fz") or name in ("PdfReadError", "PdfStreamError", "EmptyFileError",
                                          "FileDataError", "FileNotFoundError_"):
        return True
    text = str(exc).lower()
    return any(s in text for s in ("eof marker", "stream has ended", "invalid pdf header",
                                   "cannot open broken", "no objects found", "invalid number of pages",
                                   "xref", "trailer", "code=7", "broken document"))


def explain(exc: BaseException, name: str | None = None) -> str:
    """Kullanıcıya gösterilecek anlaşılır metin. `name`: ilgili dosyanın adı (varsa)."""
    from converter import ConvertError  # döngüsel içe aktarmayı önlemek için geç
    from merger import MergeError, PasswordRequired

    if isinstance(exc, (ConvertError, MergeError, PasswordRequired)):
        return str(exc)  # zaten anlaşılır yazılmış
    who = f"'{name}': " if name else ""
    if is_corrupt(exc):
        return who + _("dosya bozuk ya da geçerli bir PDF değil.")
    if isinstance(exc, MemoryError):
        return who + _("bellek yetersiz. Dosyayı daha küçük parçalara bölüp tekrar deneyin.")
    if isinstance(exc, FileNotFoundError):
        return who + _("dosya ya da klasör bulunamadı (taşınmış ya da silinmiş olabilir).")
    if isinstance(exc, PermissionError):
        return who + _("yazma/okuma izni yok ya da dosya başka bir programda açık.")
    if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
        return who + _("diskte yeterli boş yer yok.")
    if isinstance(exc, OSError):
        return who + _("dosyaya erişilemedi ({msg}).").format(msg=exc.strerror or exc)
    return who + _("beklenmeyen hata ({kind}: {msg}).").format(kind=type(exc).__name__, msg=exc)


def for_file(exc: BaseException, name: str) -> str:
    """Dosya adıyla başlayan hata satırı (ad mesajda zaten geçiyorsa tekrarlanmaz)."""
    msg = explain(exc)
    return msg if name in msg else f"{name}: {msg}"


def password_prompt(exc, name: str) -> str:
    """Şifre sorma penceresinin metni: ilk istek ile yanlış girişi ayırır."""
    if getattr(exc, "wrong", False):
        return _("Parola yanlış. '{name}' için şifreyi tekrar girin:").format(name=name)
    return _("'{name}' için şifre:").format(name=name)


def file_name(path) -> str:
    return Path(str(path)).name
