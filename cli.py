# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""PDF Araçları komut satırı: toplu iş ve otomasyon için.

Örnekler:
  python cli.py merge a.pdf b.pdf -o birlesik.pdf
  python cli.py split rapor.pdf --mode ranges --value "1-3, 4-6"
  python cli.py compress *.pdf --level medium
  python cli.py protect gizli.pdf --password 1234
  python cli.py ocr tarama.pdf --lang tur+eng --output docx
  python cli.py to-word dosya.pdf
  python cli.py redact form.pdf --patterns tc,iban --terms "Ayşe Yılmaz"
  python cli.py clean foto.jpg rapor.pdf
  python cli.py compare eski.pdf yeni.pdf
  python cli.py office tablo.xlsx sunum.pptx
  python cli.py shell install        # Gezgin sağ tık menüsü
  python cli.py gui --tab merge a.pdf b.pdf
"""
from __future__ import annotations

import argparse
import glob
import os
import sys
from pathlib import Path

from errors import explain
from i18n import _


def expand(patterns):
    out = []
    for p in patterns:
        hits = sorted(glob.glob(p)) or [p]
        out += hits
    return out


def outdir(args, path):
    d = args.dir or str(Path(path).parent)
    os.makedirs(d, exist_ok=True)
    return d


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pdfaraclari", description=_("PDF Araçları"))
    sub = ap.add_subparsers(dest="cmd", required=True)

    def files_cmd(name, help_):
        p = sub.add_parser(name, help=help_)
        p.add_argument("files", nargs="+")
        p.add_argument("-d", "--dir", help=_("çıktı klasörü (varsayılan: kaynağın yanı)"))
        p.add_argument("--password", help=_("kaynak PDF şifresi"))
        return p

    m = sub.add_parser("merge", help=_("PDF'leri birleştir"))
    m.add_argument("files", nargs="+")
    m.add_argument("-o", "--output", required=True)
    m.add_argument("--bookmarks", action="store_true", help=_("her dosya için yer imi ekle"))

    s = files_cmd("split", _("böl"))
    s.add_argument("--mode", choices=["each", "every", "ranges", "extract"], default="each")
    s.add_argument("--value", default="")

    c = files_cmd("compress", _("sıkıştır"))
    c.add_argument("--level", choices=["light", "medium", "strong"], default="medium")

    ic = files_cmd("image", _("resim (PNG/JPG/WebP) küçült"))
    ic.add_argument("--format", choices=["auto", "jpg", "png", "webp", "avif"], default="auto")
    ic.add_argument("--quality", type=int, default=82,
                    help=_("hedef yoksa kalite; hedef varsa kalite tabanı (altına inmez)"))
    ic.add_argument("--max-side", type=int, default=0, help=_("en uzun kenar px (0 = olduğu gibi)"))
    ic.add_argument("--target-mb", type=float, default=0, help=_("hedef boyut MB (0 = yok)"))
    ic.add_argument("--reduce-colors", action="store_true", help=_("PNG renk sayısını azalt"))
    ic.add_argument("--keep-resolution", action="store_true",
                    help=_("hedefte çözünürlüğü koru, kaliteyi düşür (varsayılan: kaliteyi koru)"))

    pr = files_cmd("protect", _("şifre koy"))
    pr.add_argument("--new-password", dest="newpw", required=True)
    files_cmd("unlock", _("şifreyi kaldır"))

    o = files_cmd("ocr", _("taranmış PDF'i metne çevir"))
    o.add_argument("--lang", default="tur+eng")
    o.add_argument("--output", choices=["pdf", "docx", "txt"], default="pdf")
    o.add_argument("--dpi", type=int, default=300)

    for name in ("to-word", "to-text"):
        files_cmd(name, _("PDF'i dönüştür"))
    im = files_cmd("to-images", _("PDF'i resme çevir"))
    im.add_argument("--format", choices=["png", "jpg"], default="png")
    im.add_argument("--dpi", type=int, default=150)

    rd = files_cmd("redact", _("karart (metni kalıcı siler)"))
    rd.add_argument("--terms", default="", help=_("virgülle ayrılmış kelimeler"))
    rd.add_argument("--patterns", default="", help=_("tc,iban,phone,email,card"))
    cl = files_cmd("clean", _("gizli bilgileri temizle (PDF + fotoğraf)"))
    cl.add_argument("--gps-only", action="store_true", help=_("fotoğraflarda sadece konumu sil"))
    files_cmd("office", _("Word / Excel / PowerPoint → PDF"))
    cp = sub.add_parser("compare", help=_("iki PDF'i karşılaştır"))
    cp.add_argument("old")
    cp.add_argument("new")
    cp.add_argument("-d", "--dir")

    sh = sub.add_parser("shell", help=_("Gezgin sağ tık menüsü"))
    sh.add_argument("action", choices=["install", "uninstall", "status"])

    g = sub.add_parser("gui", help=_("arayüzü aç"))
    g.add_argument("--tab", default=None)
    g.add_argument("files", nargs="*")

    a = ap.parse_args(argv)

    if a.cmd == "gui":
        import app
        app.run((["--tab", a.tab] if a.tab else []) + a.files)
        return 0
    if a.cmd == "shell":
        import shell_integration as si
        if a.action == "install":
            si.install()
            print(_("Sağ tık menüsü eklendi."))
        elif a.action == "uninstall":
            print(_("{n} menü öğesi kaldırıldı.").format(n=si.uninstall()))
        else:
            print(_("kurulu") if si.is_installed() else _("kurulu değil"))
        return 0

    import converter
    import merger
    import pdftools

    import extra_tools

    if a.cmd == "merge":
        n = merger.merge_pdfs(expand(a.files), a.output, bookmark_per_file=a.bookmarks)
        print(_("{n} sayfa -> {out}").format(n=n, out=a.output))
        return 0
    if a.cmd == "compare":
        r = extra_tools.compare_pdfs(a.old, a.new, a.dir or str(Path(a.new).parent))
        print("\n".join(r.changes) or _("Fark yok."))
        if r.out:
            print("->", r.out)
        return 0

    errors = 0
    for f in expand(a.files):
        try:
            d = outdir(a, f)
            if a.cmd == "split":
                res = pdftools.split_pdf(f, d, a.mode, a.value, a.password)
            elif a.cmd == "compress":
                r = pdftools.compress_pdf(f, d, a.level, a.password)
                res = [r.out] if r.out else []
                print(_("{f}: {before} -> {after} bayt").format(f=f, before=r.before, after=r.after)
                      + ("" if r.out else _(" (küçülmedi, yazılmadı)")))
            elif a.cmd == "image":
                import imagetools
                r = imagetools.compress_image(f, d, a.format, a.quality, a.max_side,
                                              int(a.target_mb * 1024 * 1024), a.reduce_colors,
                                              a.keep_resolution)
                res = [r.out] if r.out else []
                print(_("{f}: {before} -> {after} bayt").format(f=f, before=r.before, after=r.after)
                      + f" {r.size[0]}x{r.size[1]}" + (f" ({r.note})" if r.note else ""))
            elif a.cmd == "redact":
                r = extra_tools.redact_pdf(f, d, terms=a.terms.split(","),
                                           patterns=[p.strip() for p in a.patterns.split(",") if p.strip()],
                                           password=a.password)
                res = [r.out] if r.out else []
                print(_("{f}: {n} yer karartıldı").format(f=f, n=r.count))
            elif a.cmd == "clean":
                if f.lower().endswith(".pdf"):
                    res = [extra_tools.clean_pdf(f, d, password=a.password)]
                else:
                    res = [extra_tools.strip_image_meta(f, d, a.gps_only)[0]]
            elif a.cmd == "office":
                res = [converter.office_to_pdf(f, d)]
            elif a.cmd == "protect":
                res = [pdftools.protect_pdf(f, d, a.newpw, a.password)]
            elif a.cmd == "unlock":
                res = [pdftools.unlock_pdf(f, d, a.password)]
            elif a.cmd == "ocr":
                res = [pdftools.ocr_pdf(f, d, a.lang, a.dpi, a.output, a.password,
                                        say=lambda t: print(t, flush=True))]
            elif a.cmd == "to-word":
                res = [converter.pdf_to_docx(f, d, a.password)]
            elif a.cmd == "to-text":
                res = [converter.pdf_to_text(f, d, a.password)]
            else:
                res = converter.pdf_to_images(f, d, a.format, a.dpi, a.password)
            for r_ in res:
                print("->", r_)
        except Exception as e:
            errors += 1
            print(_("HATA {f}: {why}").format(f=f, why=explain(e, Path(f).name)), file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
