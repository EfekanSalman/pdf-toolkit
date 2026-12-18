# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Arayüz duman testi: 18 aracın hepsi iki dilde açılıyor ve geçersiz dosyada anlaşılır hata veriyor."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import os, sys
import tkinter.messagebox as mb, tkinter.simpledialog as sd
shown = []
for n in ("showerror", "showwarning", "showinfo"):
    setattr(mb, n, lambda *a, n=n, **k: shown.append((n, a[:2])))
mb.askyesno = lambda *a, **k: False
sd.askstring = lambda *a, **k: None
import app as A
A.shell_integration.is_installed = lambda: False   # kayıt defterine dokunma
A.SETTINGS = A.Path(os.environ["SETTINGS_FILE"])
a = A.App(); a.update()
keys = [k for _g, items in A.GROUPS for k, *_r in items]
for k in keys:
    a.select(k); a.update()
print("tabs", len(keys))
a.select("merge"); m = a.tab("merge")
m.add_paths([os.environ["FAKE"]]); a.update()
print("error:", shown[-1][1][1] if shown else "none")
a.on_close()
"""


@pytest.mark.parametrize("lang", ["tr", "en"])
def test_all_tools_open_and_bad_file_is_explained(lang, fake, tmp_path):
    env = dict(os.environ, PDFARACLARI_LANG=lang, PYTHONUTF8="1", PYTHONPATH=str(ROOT),
               APPDATA=str(tmp_path), SETTINGS_FILE=str(tmp_path / "s.json"), FAKE=fake)
    r = subprocess.run([sys.executable, "-W", "ignore", "-c", textwrap.dedent(SCRIPT)], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=180)
    if "TclError" in r.stderr and "display" in r.stderr.lower():
        pytest.skip("ekran yok")
    assert r.returncode == 0, r.stderr[-1500:]
    assert "tabs 18" in r.stdout
    expect = "bozuk" if lang == "tr" else "damaged"
    assert expect in r.stdout
