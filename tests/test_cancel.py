# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""İptal: kontrol noktaları, yarım çıktı bırakmama ve arayüzdeki düğme."""
import os
import subprocess
import sys
import textwrap
import threading
from pathlib import Path

import pytest

import converter
import extra_tools as X
import merger
import pdftools
from cancel import Cancelled, Token, bind, checkpoint

ROOT = Path(__file__).resolve().parent.parent


def leftovers(folder):
    return sorted(os.listdir(folder))


def test_checkpoint_only_raises_when_bound_and_set():
    checkpoint()                       # token yok: sessizce geçer
    t = Token()
    with bind(t):
        checkpoint()                   # token var ama iptal yok
        t.set()
        with pytest.raises(Cancelled):
            checkpoint()
    checkpoint()                       # bağ kalktı: iptal artık etkisiz


def test_token_is_per_thread():
    t = Token()
    t.set()
    seen = []

    def other():
        try:
            checkpoint()
            seen.append("ok")
        except Cancelled:
            seen.append("cancelled")

    with bind(t):
        th = threading.Thread(target=other)
        th.start()
        th.join()
    assert seen == ["ok"]              # başka iş parçacığı etkilenmez


def test_merge_cancel_leaves_no_file(make_pdf, out):
    files = [(make_pdf(f"{i}.pdf", 2), "") for i in range(4)]
    token = Token()
    target = os.path.join(out, "m.pdf")
    with bind(token), pytest.raises(Cancelled):
        merger.merge_pdfs(files, target, progress=lambda d, t: token.set() if d == 2 else None)
    assert leftovers(out) == []        # ne çıktı ne geçici dosya


def test_split_cancel_removes_its_folder(make_pdf, out):
    f = make_pdf("k.pdf", 6)
    token = Token()
    parts = []

    def say(text):
        parts.append(text)
        if len(parts) == 3:
            token.set()

    with bind(token), pytest.raises(Cancelled):
        pdftools.split_pdf(f, out, "each", say=say)
    assert leftovers(out) == []


def test_pdf_to_images_cancel_removes_partial_pages(make_pdf, out):
    f = make_pdf("i.pdf", 6)
    token = Token()
    orig = converter.pymupdf if hasattr(converter, "pymupdf") else None
    calls = {"n": 0}
    real = converter.unique_path

    def counting(path):
        calls["n"] += 1
        if calls["n"] == 4:            # klasör (1) + 3 sayfa sonra iptal
            token.set()
        return real(path)

    converter.unique_path = counting
    try:
        with bind(token), pytest.raises(Cancelled):
            converter.pdf_to_images(f, out, "png", 50)
    finally:
        converter.unique_path = real
    assert leftovers(out) == []


def test_extract_images_cancel_removes_folder(tablo, out):
    token = Token()
    token.set()
    with bind(token), pytest.raises(Cancelled):
        X.extract_images(tablo, out)
    assert leftovers(out) == []


def test_uncancelled_work_is_unaffected(make_pdf, out):
    files = [(make_pdf(f"{i}.pdf", 2), "") for i in range(3)]
    with bind(Token()):
        assert merger.merge_pdfs(files, os.path.join(out, "m.pdf")) == 6


UI_SCRIPT = """
import os, time, threading
import tkinter.messagebox as mb
mb.showerror = mb.showwarning = mb.showinfo = lambda *a, **k: None
mb.askyesno = lambda *a, **k: False
import app as A
import pdftools, cancel
A.shell_integration.is_installed = lambda: False
A.SETTINGS = A.Path(os.environ["SETTINGS_FILE"])
started = threading.Event()
def slow_compress(pdf, out_dir, level="medium", password=None):
    started.set()
    for _i in range(600):          # en fazla ~30 sn; iptal edilince hemen çıkar
        cancel.checkpoint()
        time.sleep(0.05)
    raise RuntimeError('beklenmedik')
pdftools.compress_pdf = slow_compress
a = A.App(); a.update()
a.select("compress"); t = a.tab("compress")
t.add_paths([os.environ["PDF"]]); a.update()
orig = t.run_btn.cget("text")
t.start()
for _i in range(100):
    a.update(); time.sleep(0.02)
    if started.is_set(): break
a.update()
print("running:", t.run_btn.cget("text"), "| busy:", t.busy)
t.run_btn.invoke(); a.update()
print("disabled:", t.run_btn.instate(["disabled"]), "|", t.status.get())
for _i in range(200):
    a.update(); time.sleep(0.02)
    if not t.busy: break
print("after:", t.run_btn.cget("text") == orig, "| busy:", t.busy, "| enabled:", not t.run_btn.instate(["disabled"]))
print("status:", t.status.get())
a.on_close()
"""


@pytest.mark.parametrize("lang,cancel_word,status_word", [("tr", "İptal", "İptal edildi"), ("en", "Cancel", "Cancelled")])
def test_cancel_button_in_batch_tab(lang, cancel_word, status_word, make_pdf, tmp_path):
    env = dict(os.environ, PDFARACLARI_LANG=lang, PYTHONUTF8="1", PYTHONPATH=str(ROOT), APPDATA=str(tmp_path),
               SETTINGS_FILE=str(tmp_path / "s.json"), PDF=make_pdf("x.pdf", 3))
    r = subprocess.run([sys.executable, "-W", "ignore", "-c", textwrap.dedent(UI_SCRIPT)], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=120)
    if "TclError" in r.stderr and "display" in r.stderr.lower():
        pytest.skip("ekran yok")
    assert r.returncode == 0, r.stderr[-1500:]
    lines = r.stdout.splitlines()
    assert cancel_word in lines[0] and "busy: True" in lines[0]       # İptal'e dönüştü
    assert "disabled: True" in lines[1]                               # basınca "iptal ediliyor"
    assert lines[2] == "after: True | busy: False | enabled: True"    # düğme eski haline döndü
    assert status_word in lines[3]


MERGE_SCRIPT = """
import os, time, threading
import tkinter.messagebox as mb, tkinter.filedialog as fd
mb.showerror = mb.showwarning = mb.showinfo = lambda *a, **k: None
mb.askyesno = lambda *a, **k: False
fd.asksaveasfilename = lambda *a, **k: os.path.join(os.environ["OUT"], "m.pdf")
import app as A
import merger, cancel
A.shell_integration.is_installed = lambda: False
A.SETTINGS = A.Path(os.environ["SETTINGS_FILE"])
started = threading.Event()
def slow_merge(items, output, passwords=None, bookmark_per_file=False, progress=None):
    started.set()
    for _i in range(600):
        cancel.checkpoint()
        time.sleep(0.05)
merger.merge_pdfs = slow_merge
a = A.App(); a.update()
a.select("merge"); t = a.tab("merge")
t.add_paths([os.environ["PDF"], os.environ["PDF2"]]); a.update()
orig = t.merge_btn.cget("text")
t.start_merge()
for _i in range(100):
    a.update(); time.sleep(0.02)
    if started.is_set(): break
print("running:", t.merge_btn.cget("text"))
t.merge_btn.invoke(); a.update()
for _i in range(200):
    a.update(); time.sleep(0.02)
    if not t.busy: break
print("after:", t.merge_btn.cget("text") == orig, t.busy, t.status.get())
a.on_close()
"""


@pytest.mark.parametrize("lang,cancel_word,status_word", [("tr", "İptal", "İptal edildi"), ("en", "Cancel", "Cancelled")])
def test_cancel_button_in_merge_tab(lang, cancel_word, status_word, make_pdf, tmp_path):
    env = dict(os.environ, PDFARACLARI_LANG=lang, PYTHONUTF8="1", PYTHONPATH=str(ROOT), APPDATA=str(tmp_path),
               SETTINGS_FILE=str(tmp_path / "s.json"), PDF=make_pdf("a.pdf", 2), PDF2=make_pdf("b.pdf", 2),
               OUT=str(tmp_path))
    r = subprocess.run([sys.executable, "-W", "ignore", "-c", textwrap.dedent(MERGE_SCRIPT)], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=120)
    if "TclError" in r.stderr and "display" in r.stderr.lower():
        pytest.skip("ekran yok")
    assert r.returncode == 0, r.stderr[-1500:]
    lines = r.stdout.splitlines()
    assert cancel_word in lines[0]
    assert lines[1].startswith("after: True False") and status_word in lines[1]
