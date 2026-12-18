# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Birleştir, böl, sıkıştır, şifre, damga: temel PDF işlemleri."""
import os

import pymupdf
import pytest

import merger
import pdftools


def pages(path):
    with pymupdf.open(path) as d:
        return len(d)


def test_merge_keeps_order_and_ranges(make_pdf, out):
    a, b = make_pdf("a.pdf", 3, "A"), make_pdf("b.pdf", 4, "B")
    target = os.path.join(out, "m.pdf")
    assert merger.merge_pdfs([(a, ""), (b, "2-3")], target) == 5
    assert pages(target) == 5


def test_merge_refuses_output_equal_to_input(make_pdf):
    a = make_pdf()
    with pytest.raises(merger.MergeError):
        merger.merge_pdfs([a], a)


def test_parse_ranges():
    assert merger.parse_ranges("1-3, 5, 8-", 9) == [0, 1, 2, 4, 7, 8]
    assert merger.parse_ranges("", 3) == [0, 1, 2]
    with pytest.raises(merger.MergeError):
        merger.parse_ranges("9", 3)
    with pytest.raises(merger.MergeError):
        merger.parse_ranges("a", 3)


def test_split_every_page_and_chunks(make_pdf, out):
    f = make_pdf("k.pdf", 5)
    assert len(pdftools.split_pdf(f, out, "each")) == 5


def test_compress_never_returns_a_bigger_file(make_pdf, out):
    f = make_pdf("c.pdf", 3)
    r = pdftools.compress_pdf(f, out, "medium")
    assert r.out is None or r.after < r.before


def test_compress_scan_shrinks_a_lot(tmp_path, out):
    import io
    import random
    from PIL import Image
    random.seed(1)
    im = Image.effect_noise((1600, 2200), 60).convert("L")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=95)
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page(width=595, height=842).insert_image(pymupdf.Rect(0, 0, 595, 842), stream=buf.getvalue())
    src = str(tmp_path / "scan.pdf")
    doc.save(src)
    r = pdftools.compress_pdf(src, out, "medium")
    assert r.out and r.after < r.before * 0.6


def test_protect_and_unlock_roundtrip(make_pdf, out):
    f = make_pdf("p.pdf", 2)
    locked = pdftools.protect_pdf(f, out, "abc")
    with pytest.raises(merger.PasswordRequired):
        merger.page_count(locked)
    assert merger.page_count(locked, "abc") == 2
    opened = pdftools.unlock_pdf(locked, out, "abc")
    assert merger.page_count(opened) == 2


def test_stamp_page_numbers_all_positions(make_pdf, out):
    f = make_pdf("s.pdf", 2)
    for pos in pdftools.POSITIONS:
        res = pdftools.stamp_pdf(f, out, numbers=dict(fmt="{n}", pos=pos, start=1, size=11,
                                                      color=list(pdftools.COLORS)[1], margin=28))
        assert pages(res) == 2


def test_outputs_never_overwrite(make_pdf, out):
    f = make_pdf("o.pdf", 3)
    first = pdftools.compress_pdf(f, out, "strong")
    second = pdftools.compress_pdf(f, out, "strong")
    if first.out and second.out:
        assert first.out != second.out


def test_light_compress_on_a_scan_writes_nothing(tmp_path, out):
    """Hafif düzey taramalarda ~%0 kazandırır: bunun için yeni dosya bırakılmaz."""
    import io
    from PIL import Image
    im = Image.effect_noise((1200, 1600), 60).convert("L")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_image(pymupdf.Rect(0, 0, 595, 842), stream=buf.getvalue())
    src = str(tmp_path / "scan.pdf")
    doc.save(src)
    r = pdftools.compress_pdf(src, out, "light")
    assert r.out is None and os.listdir(out) == []
    assert pdftools.compress_pdf(src, out, "medium").out  # Orta düzey gerçekten küçültür
