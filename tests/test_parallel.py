# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Çok işlemcili sayfa işleri: sonuç tek süreçle aynı, sırayla, iptalde temiz."""
import os
import shutil
from pathlib import Path

import pymupdf
import pytest
from PIL import Image

import converter
import parallel
from cancel import Cancelled, Token, bind


@pytest.fixture(scope="module", autouse=True)
def _close_pool():
    yield
    parallel.shutdown()


@pytest.fixture
def twelve(make_pdf):
    return make_pdf("on_iki.pdf", 12)


def names(folder):
    return sorted(os.listdir(folder))


def test_chunks_keep_order_and_cover_everything():
    items = list(range(50))
    parts = parallel.chunks(items, 7)
    assert [x for p in parts for x in p] == items
    assert len(parts) <= 7


def test_pdf_to_images_parallel_matches_sequential(twelve, tmp_path, monkeypatch):
    par, seq = tmp_path / "par", tmp_path / "seq"
    par.mkdir()
    seq.mkdir()
    assert parallel.usable(12)
    a = converter.pdf_to_images(twelve, str(par), "png", 60)
    monkeypatch.setattr(parallel, "usable", lambda n: False)
    b = converter.pdf_to_images(twelve, str(seq), "png", 60)
    assert [os.path.basename(x) for x in a] == [os.path.basename(x) for x in b]
    assert len(a) == 12
    for x, y in zip(a, b):
        ia, ib = Image.open(x), Image.open(y)
        assert ia.size == ib.size and ia.tobytes() == ib.tobytes()   # birebir aynı sayfa resmi


def test_jpg_output_is_a_valid_image(twelve, out):
    files = converter.pdf_to_images(twelve, out, "jpg", 60)
    assert len(files) == 12 and all(f.endswith(".jpg") for f in files)
    with Image.open(files[0]) as im:
        im.load()
        assert im.format == "JPEG"


def test_parallel_render_respects_cancel_and_leaves_nothing(twelve, out):
    token = Token()
    token.set()
    with bind(token), pytest.raises(Cancelled):
        converter.pdf_to_images(twelve, out, "png", 60)
    assert os.listdir(out) == []


def test_encrypted_pdf_renders_in_workers(tmp_path, out):
    doc = pymupdf.open()
    for i in range(8):
        doc.new_page().insert_text((50, 50), f"gizli {i}")
    src = tmp_path / "enc.pdf"
    doc.save(src, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="abc", owner_pw="abc")
    files = converter.pdf_to_images(str(src), out, "png", 40, "abc")
    assert len(files) == 8


def test_thumb_worker_returns_pixels(twelve):
    res = parallel.thumb_pages((twelve, None, [0, 5], 150, 190))
    assert [r[0] for r in res] == [0, 5]
    idx, w, h, data = res[0]
    assert data is not None and len(data) == w * h * 3 and w <= 150 and h <= 190


def test_broken_pool_falls_back(twelve, out, monkeypatch):
    def boom(*a, **k):
        raise parallel.BrokenProcessPool("boom")
    monkeypatch.setattr(parallel, "map_ordered", boom)
    files = converter.pdf_to_images(twelve, out, "png", 40)   # sırayla yapılır
    assert len(files) == 12


def test_ocr_worker_when_tesseract_is_installed(tmp_path):
    import pdftools
    td = pdftools.tessdata_dir()
    if not td or "eng" not in pdftools.ocr_languages():
        pytest.skip("Tesseract kurulu değil")
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((60, 120), "Hello world invoice", fontsize=28)
    src = tmp_path / "o.pdf"
    doc.save(src)
    data = parallel.ocr_page((str(src), None, 0, 200, "eng", td))
    with pymupdf.open("pdf", data) as one:
        assert "invoice" in one[0].get_text().lower()


def test_launcher_does_not_start_the_app_in_helper_processes():
    """Yardımcı süreçler PDFAraclari.pyw'yi '__mp_main__' olarak içe aktarır; uygulama açılmamalı."""
    import subprocess
    import sys
    root = Path(__file__).resolve().parent.parent
    code = ("import runpy,sys; m = runpy.run_path(r'%s', run_name='__mp_main__'); "
            "print('guarded' if callable(m.get('main')) else 'no-main')" % (root / "PDFAraclari.pyw"))
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30,
                       env=dict(os.environ, PYTHONUTF8="1", PDFARACLARI_LANG="tr"))
    assert r.returncode == 0 and "guarded" in r.stdout, r.stderr[-800:]
