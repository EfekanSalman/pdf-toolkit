# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""İngilizce modda uygulama çekirdeği (ayrı süreçte: dil içe aktarırken sabitlenir)."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run_en(code: str, cwd) -> str:
    env = dict(os.environ, PDFARACLARI_LANG="en", PYTHONUTF8="1", PYTHONPATH=str(ROOT))
    r = subprocess.run([sys.executable, "-W", "ignore", "-c", textwrap.dedent(code)], cwd=cwd, env=env,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-1500:]
    return r.stdout


def test_error_messages_and_names_in_english(make_pdf, broken, encrypted, tmp_path):
    f = make_pdf("e.pdf", 3)
    out = run_en(f"""
        import os, merger, pdftools, converter
        from errors import explain
        def msg(fn):
            try: fn()
            except Exception as e: return explain(e)
        print(msg(lambda: pdftools.compress_pdf(r"{broken}", r"{tmp_path}", "medium")))
        print(msg(lambda: merger.page_count(r"{encrypted}", "x")))
        print(msg(lambda: pdftools.compress_pdf(r"{f}", r"{tmp_path / 'none'}", "medium")))
        r = pdftools.compress_pdf(r"{f}", r"{tmp_path}", "strong")
        print(os.path.basename(r.out) if r.out else "no-gain")
        print(pdftools.POSITIONS[0], list(pdftools.COLORS)[2])
    """, tmp_path).splitlines()
    assert "damaged" in out[0]
    assert out[1] == "Wrong password for 'sifreli.pdf'."
    assert out[2].startswith("Output folder not found")
    assert out[3] in ("no-gain", "e_small.pdf")
    assert out[4] == "Bottom center Red"


def test_output_suffixes_are_english(kisisel, tmp_path):
    out = run_en(f"""
        import extra_tools as X, os
        print(os.path.basename(X.redact_pdf(r"{kisisel}", r"{tmp_path}", terms=["ZEYTIN"]).out))
        print(os.path.basename(X.clean_pdf(r"{kisisel}", r"{tmp_path}")))
    """, tmp_path).splitlines()
    assert out == ["kisisel_redacted.pdf", "kisisel_clean.pdf"]
