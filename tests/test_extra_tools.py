# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Karart, bilgi temizle, sayfa düzeni, karşılaştır, çıkar, form, yer imi."""
import os

import openpyxl
import pymupdf
import pytest
from PIL import Image

import extra_tools as X
from conftest import SENSITIVE, page_text


# ----------------------------------------------------------------- karart
def test_redact_removes_text_for_real(kisisel, out):
    r = X.redact_pdf(kisisel, out, terms=["ZEYTIN"], patterns=list(X.PATTERNS))
    text = page_text(r.out)
    for secret in ("10000000146", "TR33", "0532", "ayse@", "4111", "ZEYTIN"):
        assert secret not in text, secret
    assert "Basvuru" in text  # istenmeyen yer karartılmamalı


def test_redact_ignores_invalid_tc(kisisel, out):
    r = X.redact_pdf(kisisel, out, patterns=["tc"])
    assert "12345678901" in page_text(r.out)  # sağlama toplamı tutmayan numara kalır


def test_redact_manual_area(kisisel, out):
    r = X.redact_pdf(kisisel, out, areas={0: [(0.0, 0.0, 1.0, 0.2)]})
    assert r.count >= 1


def test_redact_needs_something_to_do(kisisel, out):
    with pytest.raises(X.ConvertError):
        X.redact_pdf(kisisel, out)


# ------------------------------------------------------- bilgi temizleme
def test_clean_pdf_drops_metadata(kisisel, out, tmp_path):
    doc = pymupdf.open(kisisel)
    doc.set_metadata({"author": "Ayşe Yılmaz", "title": "Gizli"})
    doc.saveIncr()
    doc.close()
    cleaned = X.clean_pdf(kisisel, out)
    meta = pymupdf.open(cleaned).metadata
    assert not meta.get("author") and not meta.get("title")


def test_strip_image_meta_is_lossless_and_keeps_orientation(tmp_path, out):
    src = tmp_path / "f.jpg"
    im = Image.new("RGB", (64, 48), (10, 120, 200))
    exif = Image.Exif()
    exif[0x0112] = 6   # yönlendirme
    exif[0x010F] = "Kamera"
    im.save(src, "JPEG", quality=95, exif=exif)
    dst, _note = X.strip_image_meta(str(src), out)
    res = Image.open(dst)
    assert res.getexif().get(0x0112) == 6
    assert 0x010F not in res.getexif()
    assert res.convert("RGB").tobytes() == Image.open(src).convert("RGB").tobytes()


# ------------------------------------------------------------ sayfa düzeni
@pytest.mark.parametrize("n", [2, 4, 9])
def test_nup_page_count(kitap, out, n):
    res = X.nup_pdf(kitap, out, n, border=True)
    assert len(pymupdf.open(res)) == -(-6 // n)


def test_fit_paper_makes_pages_equal(kitap, out):
    res = X.fit_paper_pdf(kitap, out, "A5", 5)
    sizes = {(round(p.rect.width), round(p.rect.height)) for p in pymupdf.open(res)}
    assert sizes == {(420, 595)}


def test_crop_by_margins(kitap, out):
    res = X.crop_pdf(kitap, out, auto=False, margins_mm=(10, 10, 10, 10))
    page = pymupdf.open(res)[0]
    assert page.rect.width < 595 - 50


def test_booklet_sheet_count(kitap, out):
    assert len(pymupdf.open(X.booklet_pdf(kitap, out))) == 4  # 6 sayfa -> 8'e tamamlanır -> 4 yaprak yüzü


# ------------------------------------------------------------- karşılaştır
def test_compare_finds_changes_and_ignores_identical(tmp_path, out):
    def mk(name, line):
        d = pymupdf.open()
        d.new_page().insert_text((60, 80), line, fontsize=12)
        d.save(tmp_path / name)
        return str(tmp_path / name)
    old, new = mk("e.pdf", "Kira bedeli 10.000 TL"), mk("y.pdf", "Kira bedeli 12.500 TL")
    res = X.compare_pdfs(old, new, out)
    assert res.changes and res.out and os.path.exists(res.out)
    same = X.compare_pdfs(old, old, out)
    assert same.out is None and not same.changes


# ------------------------------------------------------------------- çıkar
def test_extract_images_tables_attachments(tablo, out):
    assert len(X.extract_images(tablo, out)) == 1
    xlsx, count = X.extract_tables(tablo, out)
    assert count >= 1
    rows = [[c.value for c in r] for r in openpyxl.load_workbook(xlsx).worksheets[0].iter_rows()]
    assert rows[0][0] == "Ürün"
    assert rows[1][2] == 1250.5  # "1.250,50" sayıya çevrilir
    att = X.extract_attachments(tablo, out)
    assert att and open(att[0], "rb").read() == b"merhaba"


# -------------------------------------------------------------------- form
def test_form_fill_and_flatten(form, out):
    fields = X.read_form(form)
    assert {f["name"] for f in fields} == {"adsoyad", "onay"}
    filled = X.fill_form(form, out, {"adsoyad": "Ayşe Yılmaz", "onay": True})
    values = {f["name"]: f["value"] for f in X.read_form(filled)}
    assert values["adsoyad"] == "Ayşe Yılmaz"
    flat = X.fill_form(form, out, {"adsoyad": "Ayşe Yılmaz"}, flatten=True)
    assert X.read_form(flat) == [] and "Ayşe" in page_text(flat)


# ---------------------------------------------------------------- yer imi
def test_toc_guess_and_write(kitap, out):
    guessed = X.guess_toc(kitap)
    assert [t[1] for t in guessed][:2] == ["Bölüm 1", "Bölüm 2"]
    res = X.write_toc(kitap, out, guessed)
    toc, total = X.read_toc(res)
    assert total == 6 and [t[1] for t in toc] == [t[1] for t in guessed]
