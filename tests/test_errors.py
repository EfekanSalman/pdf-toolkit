# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Hata mesajları: kullanıcı ham kütüphane hatası değil, anlaşılır metin görmeli."""
import os

import pytest

import converter
import merger
import pdftools
from errors import explain, for_file

RAW_MARKERS = ("Fz", "code=7", "Stream has ended", "EOF marker", "Traceback", "tmp")


def message(fn):
    with pytest.raises(Exception) as info:
        fn()
    return explain(info.value)


@pytest.mark.parametrize("opener", [
    lambda p, out: pdftools.compress_pdf(p, out, "medium"),
    lambda p, out: merger.merge_pdfs([p], os.path.join(out, "m.pdf")),
    lambda p, out: pdftools.split_pdf(p, out, "each"),
])
@pytest.mark.parametrize("bad", ["broken", "fake"])
def test_damaged_files_get_plain_message(request, out, opener, bad):
    path = request.getfixturevalue(bad)
    msg = message(lambda: opener(path, out))
    assert "bozuk" in msg
    assert not any(m in msg for m in RAW_MARKERS), msg


def test_missing_input_file(out):
    msg = message(lambda: merger.merge_pdfs([os.path.join(out, "yok.pdf")], os.path.join(out, "m.pdf")))
    assert "bulunamadı" in msg and "yok.pdf" in msg


def test_missing_output_folder(make_pdf, tmp_path):
    gone = str(tmp_path / "olmayan klasör")
    f = make_pdf()
    for fn in (lambda: pdftools.compress_pdf(f, gone, "strong"),
               lambda: merger.merge_pdfs([f], os.path.join(gone, "m.pdf"))):
        msg = message(fn)
        assert "klasörü bulunamadı" in msg and "olmayan klasör" in msg
        assert "tmp" not in msg


def test_password_required_vs_wrong(encrypted):
    with pytest.raises(merger.PasswordRequired) as none:
        merger.page_count(encrypted)
    with pytest.raises(merger.PasswordRequired) as wrong:
        merger.page_count(encrypted, "yanlis")
    assert not none.value.wrong and wrong.value.wrong
    assert "gerekli" in str(none.value) and "yanlış" in str(wrong.value)
    assert "\\" not in str(wrong.value) and "/" not in str(wrong.value)  # tam yol gösterilmez
    with pytest.raises(merger.PasswordRequired) as w2:
        converter._open_fitz(encrypted, "yanlis")
    assert w2.value.wrong
    assert merger.page_count(encrypted, "abc") == 1


def test_for_file_does_not_repeat_the_name():
    e = merger.MergeError("'a.pdf' açılamadı: x")
    assert for_file(e, "a.pdf").count("a.pdf") == 1
    assert for_file(ValueError("x"), "b.pdf").startswith("b.pdf: ")


def test_os_errors_are_explained():
    assert "izni" in explain(PermissionError())
    assert "boş yer" in explain(OSError(28, "No space left"))
    assert "bellek" in explain(MemoryError())
    assert "beklenmeyen hata" in explain(RuntimeError("boom"))
