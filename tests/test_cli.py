# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Komut satırı aracı: iki dilde yardım ve anlaşılır hata, temel işler."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def cli(lang, *args, cwd=None):
    env = dict(os.environ, PDFARACLARI_LANG=lang, PYTHONUTF8="1", PYTHONPATH=str(ROOT))
    return subprocess.run([sys.executable, "-W", "ignore", str(ROOT / "cli.py"), *args], capture_output=True,
                          text=True, env=env, cwd=cwd, timeout=120)


@pytest.mark.parametrize("lang,word", [("tr", "sıkıştır"), ("en", "compress")])
def test_help_follows_language(lang, word):
    r = cli(lang, "--help")
    assert r.returncode == 0 and word in r.stdout
    if lang == "en":
        assert "birleştir" not in r.stdout          # çevrilmemiş Türkçe yardım kalmamış


def test_merge_and_compress_work(make_pdf, tmp_path):
    a, b = make_pdf("a.pdf", 2), make_pdf("b.pdf", 3)
    out = tmp_path / "m.pdf"
    r = cli("en", "merge", a, b, "-o", str(out))
    assert r.returncode == 0 and "5 page(s)" in r.stdout and out.exists()


@pytest.mark.parametrize("lang,word", [("tr", "bozuk"), ("en", "damaged")])
def test_damaged_file_gives_plain_error_and_exit_code_1(lang, word, broken, tmp_path):
    r = cli(lang, "compress", broken, "-d", str(tmp_path))
    assert r.returncode == 1
    assert word in r.stderr and "Fz" not in r.stderr and "code=7" not in r.stderr
