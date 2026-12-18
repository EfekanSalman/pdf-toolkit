# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ortak test altyapısı: küçük PDF'leri koddan üretir (depoda ikili dosya yok)."""
import os
import sys
from pathlib import Path

# Testler her zaman Türkçe (kaynak dil) çalışır; kullanıcının ayar dosyasına dokunmaz.
os.environ["PDFARACLARI_LANG"] = "tr"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pymupdf  # noqa: E402
import pytest  # noqa: E402

SENSITIVE = {
    "tc": "10000000146",
    "iban": "TR33 0006 1005 1978 6457 8413 26",
    "phone": "0532 123 45 67",
    "email": "ayse@example.com",
    "card": "4111 1111 1111 1111",
    "word": "ZEYTIN",
}


def _text_pdf(path: Path, pages: list[list[str]], size: int = 11):
    doc = pymupdf.open()
    for lines in pages:
        page = doc.new_page()
        y = 72
        for line in lines:
            page.insert_text((60, y), line, fontsize=size)
            y += size * 2
    doc.save(path)
    doc.close()
    return str(path)


@pytest.fixture
def out(tmp_path):
    d = tmp_path / "out"
    d.mkdir()
    return str(d)


@pytest.fixture
def make_pdf(tmp_path):
    def make(name="a.pdf", pages=3, text="Sayfa"):
        return _text_pdf(tmp_path / name, [[f"{text} {i + 1}"] for i in range(pages)])
    return make


@pytest.fixture
def kisisel(tmp_path):
    lines = [f"{k}: {v}" for k, v in SENSITIVE.items()] + ["Geçersiz TC: 12345678901", "Basvuru formu"]
    return _text_pdf(tmp_path / "kisisel.pdf", [lines])


@pytest.fixture
def kitap(tmp_path):
    doc = pymupdf.open()
    for i in range(6):
        p = doc.new_page()
        p.insert_text((60, 90), f"Bölüm {i + 1}", fontsize=28)
        p.insert_text((60, 140), "Düz metin " * 5, fontsize=10)
    doc.save(tmp_path / "kitap.pdf")
    return str(tmp_path / "kitap.pdf")


@pytest.fixture
def tablo(tmp_path):
    from PIL import Image
    img = tmp_path / "r.png"
    Image.new("RGB", (120, 80), (200, 30, 30)).save(img)
    doc = pymupdf.open()
    p = doc.new_page()
    x0, y0, w, h = 60, 100, 100, 24
    rows = [["Ürün", "Adet", "Fiyat"], ["Kalem", "3", "1.250,50"], ["Defter", "10", "35,00"]]
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            rect = pymupdf.Rect(x0 + c * w, y0 + r * h, x0 + (c + 1) * w, y0 + (r + 1) * h)
            p.draw_rect(rect, color=(0, 0, 0), width=0.8)
            p.insert_text((rect.x0 + 6, rect.y0 + 16), val, fontsize=10)
    p.insert_image(pymupdf.Rect(60, 300, 160, 366), filename=str(img))
    doc.embfile_add("not.txt", b"merhaba", desc="ek")
    doc.save(tmp_path / "tablo.pdf")
    return str(tmp_path / "tablo.pdf")


@pytest.fixture
def form(tmp_path):
    doc = pymupdf.open()
    p = doc.new_page()
    for name, y, typ in (("adsoyad", 100, pymupdf.PDF_WIDGET_TYPE_TEXT), ("onay", 140, pymupdf.PDF_WIDGET_TYPE_CHECKBOX)):
        w = pymupdf.Widget()
        w.field_name, w.field_type, w.rect = name, typ, pymupdf.Rect(100, y, 300, y + 20)
        p.add_widget(w)
    doc.save(tmp_path / "form.pdf")
    return str(tmp_path / "form.pdf")


@pytest.fixture
def broken(tmp_path):
    good = _text_pdf(tmp_path / "g.pdf", [["x"]] * 40)
    data = Path(good).read_bytes()[:600]
    p = tmp_path / "bozuk.pdf"
    p.write_bytes(data)
    return str(p)


@pytest.fixture
def fake(tmp_path):
    p = tmp_path / "sahte.pdf"
    p.write_bytes(b"merhaba")
    return str(p)


@pytest.fixture
def encrypted(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 50), "gizli")
    p = tmp_path / "sifreli.pdf"
    doc.save(p, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="abc", owner_pw="abc")
    return str(p)


def page_text(path: str) -> str:
    with pymupdf.open(path) as d:
        return " ".join(pg.get_text() for pg in d)
