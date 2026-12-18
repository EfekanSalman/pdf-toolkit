# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ağır sayfa işlerini (resme çevirme, OCR, küçük resim) birden çok işlemciye dağıtır.

PyMuPDF iş parçacıklarında hızlanmaz (GIL), bu yüzden ayrı süreçler kullanılır. Havuz
tembel açılır; uygulama kapanırken `shutdown()` çağrılır. Havuz kurulamazsa çağıranlar
sırayla (tek süreçte) çalışmaya düşer.

Çalışan işlevler modül düzeyinde ve hafiftir: yeni süreç yalnızca pymupdf'i yükler.
"""
from __future__ import annotations

import concurrent.futures as cf
import multiprocessing
import os
import threading
import time
from concurrent.futures.process import BrokenProcessPool
from typing import Callable, Iterable, Iterator

import cancel

MIN_PAGES = 6                      # bundan azında süreç açmaya değmez
_lock = threading.Lock()
_pool: cf.ProcessPoolExecutor | None = None
_last_used = time.monotonic()


def workers() -> int:
    n = os.cpu_count() or 2
    return max(1, min(8, n - 1))


def _init_worker():
    os.environ["OMP_THREAD_LIMIT"] = "1"  # Tesseract: süreç başına tek iş parçacığı


def pool() -> cf.ProcessPoolExecutor:
    global _pool, _last_used
    with _lock:
        _last_used = time.monotonic()
        if _pool is None:
            _pool = cf.ProcessPoolExecutor(max_workers=workers(), mp_context=multiprocessing.get_context("spawn"),
                                           initializer=_init_worker)
        return _pool


def reset():
    """Bozulan havuzu bırakır (bir sonraki çağrıda yenisi açılır)."""
    global _pool
    with _lock:
        p, _pool = _pool, None
    if p is not None:
        p.shutdown(wait=False, cancel_futures=True)


def shutdown():
    reset()


def _noop():
    return None


def warm(n: int = 4):
    """Süreçleri önceden başlatır (ilk kullanımdaki ~1 sn bekleme kalkar). Arayüzü bloklamaz."""
    try:
        for _i in range(min(n, workers())):
            pool().submit(_noop)
    except Exception:
        reset()


def idle_shutdown(seconds: float = 90.0):
    """Bir süredir kullanılmayan havuzu kapatır (boşta bellek tutmasın)."""
    if _pool is not None and time.monotonic() - _last_used > seconds:
        reset()


def usable(n_items: int) -> bool:
    return workers() > 1 and n_items >= MIN_PAGES


def chunks(items: list, parts: int | None = None) -> list[list]:
    """Sırayı koruyarak listeyi ardışık parçalara böler (erken sayfalar önce biter)."""
    parts = parts or workers() * 3
    size = max(1, -(-len(items) // parts))
    return [items[i:i + size] for i in range(0, len(items), size)]


def map_ordered(fn: Callable, tasks: Iterable) -> Iterator:
    """`fn`i görevlere süreçlerde uygular, sonuçları GÖREV SIRASIYLA verir.

    Bekleme sırasında cancel.checkpoint() çağrılır; iptalde bekleyen görevler atılır,
    çalışanların bitmesi beklenir (iptalden sonra dosya yazılmasın) ve Cancelled fırlar.
    """
    futures = [pool().submit(fn, t) for t in tasks]
    try:
        for f in futures:
            while True:
                try:
                    yield f.result(timeout=0.1)
                    break
                except cf.TimeoutError:
                    cancel.checkpoint()
            cancel.checkpoint()
    except BaseException:
        for f in futures:
            f.cancel()
        cf.wait([f for f in futures if not f.cancelled()], timeout=30)
        raise


# ----------------------------------------------------------------- çalışanlar
def save_pixmap(pix, path: str):
    """Sayfa resmini kaydeder. JPG'de Pillow, PyMuPDF'in kodlayıcısından ~4 kat hızlıdır
    (aynı kalite: 92, renk alt örneklemesi yok → metin kenarları net kalır)."""
    if path.lower().endswith((".jpg", ".jpeg")):
        from PIL import Image

        Image.frombytes("RGB", (pix.width, pix.height), pix.samples).save(path, "JPEG", quality=92, subsampling=0)
    else:
        pix.save(path)


def _open(path, password):
    import pymupdf

    doc = pymupdf.open(path)
    if doc.needs_pass:
        doc.authenticate(password or "")
    return doc


def render_pages(job):
    """(yol, parola, [(sayfa, çıktı_yolu)], dpi) -> yazılan dosya sayısı."""
    path, password, items, dpi = job
    doc = _open(path, password)
    try:
        for idx, out in items:
            save_pixmap(doc[idx].get_pixmap(dpi=dpi, alpha=False), out)
    finally:
        doc.close()
    return len(items)


def thumb_pages(job):
    """(yol, parola, [sayfa], genişlik, yükseklik) -> [(sayfa, w, h, RGB baytları)] (hatalıysa None)."""
    import pymupdf

    path, password, idxs, tw, th = job
    doc = _open(path, password)
    out = []
    try:
        for idx in idxs:
            try:
                pg = doc[idx]
                z = min(tw / pg.rect.width, th / pg.rect.height)
                pix = pg.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False)
                out.append((idx, pix.width, pix.height, bytes(pix.samples)))
            except Exception:
                out.append((idx, 0, 0, None))
    finally:
        doc.close()
    return out


def ocr_page(job):
    """(yol, parola, sayfa, dpi, dil, tessdata) -> o sayfanın aranabilir PDF baytları."""
    path, password, idx, dpi, lang, tessdata = job
    doc = _open(path, password)
    try:
        return doc[idx].get_pixmap(dpi=dpi).pdfocr_tobytes(language=lang, tessdata=tessdata)
    finally:
        doc.close()


__all__ = ["BrokenProcessPool", "chunks", "map_ordered", "pool", "reset", "shutdown", "usable", "workers"]
