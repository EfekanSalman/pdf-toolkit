# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Karart, Bilgi temizle, Sayfa düzeni ve İçerik çıkar sekmeleri (toplu iş)."""
from __future__ import annotations

import io
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

import extra_tools as X
import pdftools
from batch_tab import BatchTab
from converter import ConvertError
from i18n import _
from ui_common import pal

IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp", ".gif")


def _row(parent, pady=(8, 0)):
    f = ttk.Frame(parent)
    f.pack(fill="x", pady=pady)
    return f


# ------------------------------------------------------------------ KARART
class AreaDialog(tk.Toplevel):
    """Sayfa önizlemesinde fareyle karartılacak alanları seçme."""

    W = 560

    def __init__(self, master, pdf: str, pw, npages: int, areas: dict):
        super().__init__(master)
        self.title(_("Karartılacak alanları seçin — {name}").format(name=Path(pdf).name))
        self.configure(bg=pal()["bg"])
        self.transient(master.winfo_toplevel())
        self.grab_set()
        self.pdf, self.pw, self.n = pdf, pw, npages
        self.areas = {k: list(v) for k, v in areas.items()}
        self.page = 0
        self.img = None
        self.size = (1, 1)
        self.drag = None
        self.result = None

        top = ttk.Frame(self, padding=(12, 10))
        top.pack(fill="x")
        ttk.Button(top, text="◀", width=3, command=lambda: self.goto(self.page - 1)).pack(side="left")
        self.lbl = ttk.Label(top, width=14, anchor="center")
        self.lbl.pack(side="left", padx=6)
        ttk.Button(top, text="▶", width=3, command=lambda: self.goto(self.page + 1)).pack(side="left")
        ttk.Button(top, text=_("Son alanı geri al"), command=self.undo).pack(side="left", padx=(16, 6))
        ttk.Button(top, text=_("Bu sayfayı temizle"), command=self.clear_page).pack(side="left")
        ttk.Label(self, text=_("Fareyle sürükleyerek kutu çizin. Sağ tık: kutuyu sil."),
                  style="Muted.TLabel").pack(anchor="w", padx=12)
        self.c = tk.Canvas(self, width=self.W, height=720, highlightthickness=0, bd=0, bg=pal()["bg"],
                           cursor="crosshair")
        self.c.pack(padx=12, pady=8)
        bot = ttk.Frame(self, padding=(12, 0, 12, 12))
        bot.pack(fill="x")
        self.count = ttk.Label(bot, style="Muted.TLabel")
        self.count.pack(side="left")
        ttk.Button(bot, text=_("Tamam"), style="Accent.TButton", command=self.ok).pack(side="right")
        ttk.Button(bot, text=_("Vazgeç"), command=self.destroy).pack(side="right", padx=8)
        self.c.bind("<ButtonPress-1>", self._down)
        self.c.bind("<B1-Motion>", self._move)
        self.c.bind("<ButtonRelease-1>", self._up)
        self.c.bind("<Button-3>", self._delete_at)
        self.bind("<Left>", lambda e: self.goto(self.page - 1))
        self.bind("<Right>", lambda e: self.goto(self.page + 1))
        self.bind("<Control-z>", lambda e: self.undo())
        self.goto(0)

    def goto(self, p):
        if not 0 <= p < self.n:
            return
        self.page = p
        png, w, h = pdftools.render_page_png(self.pdf, p, self.W, self.pw)
        im = Image.open(io.BytesIO(png))
        if im.height > 720:
            im = im.resize((int(im.width * 720 / im.height), 720))
        self.img = ImageTk.PhotoImage(im)
        self.size = (im.width, im.height)
        self.c.configure(width=im.width, height=im.height)
        self.lbl.configure(text=_("Sayfa {p} / {n}").format(p=p + 1, n=self.n))
        self.redraw()

    def redraw(self):
        c = self.c
        c.delete("all")
        c.create_image(0, 0, image=self.img, anchor="nw")
        w, h = self.size
        for fr in self.areas.get(self.page, []):
            c.create_rectangle(fr[0] * w, fr[1] * h, fr[2] * w, fr[3] * h, fill="black",
                               stipple="gray50", outline="#dc2626", width=2)
        total = sum(len(v) for v in self.areas.values())
        self.count.configure(text=_("Toplam {total} alan ({pages} sayfada)").format(
            total=total, pages=len([k for k, v in self.areas.items() if v])))

    def _down(self, e):
        self.drag = (e.x, e.y)

    def _move(self, e):
        if self.drag:
            self.c.delete("tmp")
            self.c.create_rectangle(*self.drag, e.x, e.y, outline="#dc2626", width=2, dash=(4, 3), tags="tmp")

    def _up(self, e):
        if not self.drag:
            return
        (x0, y0), self.drag = self.drag, None
        w, h = self.size
        x0, x1 = sorted((min(max(x0, 0), w), min(max(e.x, 0), w)))
        y0, y1 = sorted((min(max(y0, 0), h), min(max(e.y, 0), h)))
        if x1 - x0 > 4 and y1 - y0 > 4:
            self.areas.setdefault(self.page, []).append((x0 / w, y0 / h, x1 / w, y1 / h))
        self.redraw()

    def _delete_at(self, e):
        w, h = self.size
        lst = self.areas.get(self.page, [])
        for k in range(len(lst) - 1, -1, -1):
            a = lst[k]
            if a[0] * w <= e.x <= a[2] * w and a[1] * h <= e.y <= a[3] * h:
                del lst[k]
                break
        self.redraw()

    def undo(self):
        if self.areas.get(self.page):
            self.areas[self.page].pop()
        self.redraw()

    def clear_page(self):
        self.areas[self.page] = []
        self.redraw()

    def ok(self):
        self.result = {k: v for k, v in self.areas.items() if v}
        self.destroy()


class RedactTab(BatchTab):
    KEY = "redact"
    RUN_TEXT = _("Karart")
    TREE_ROWS = 3
    DROP_HEIGHT = 84
    INFO_HEAD = _("Elle alan")
    INFO_WIDTH = 90
    OUT_HINT = _("Çıktı 'dosyaadı_karartilmis.pdf' olur. Karartılan metin dosyadan gerçekten silinir, geri alınamaz.")

    def build_options(self, f):
        self.areas: dict[str, dict] = {}
        self.terms = tk.StringVar()
        self.pat = {k: tk.BooleanVar(value=k in ("tc", "iban")) for k in X.PATTERNS}
        self.fill = tk.StringVar(value="black")
        self.meta = tk.BooleanVar(value=True)

        r = _row(f, (0, 0))
        ttk.Label(r, text=_("Kelimeler"), style="Section.TLabel").pack(side="left")
        ttk.Entry(r, textvariable=self.terms, width=46).pack(side="left", padx=10)
        ttk.Label(r, text=_("Virgülle ayırın. Örn: Ayşe Yılmaz, Proje X"), style="Muted.TLabel").pack(side="left")
        r = _row(f)
        ttk.Label(r, text=_("Otomatik bul"), style="Section.TLabel").pack(side="left")
        for k, (name, _rx, _ok) in X.PATTERNS.items():
            ttk.Checkbutton(r, text=name, variable=self.pat[k]).pack(side="left", padx=(12, 0))
        r = _row(f)
        ttk.Label(r, text=_("Elle alan"), style="Section.TLabel").pack(side="left")
        ttk.Button(r, text=_("Seçili PDF'te alan seç…"), command=self.pick_areas).pack(side="left", padx=10)
        ttk.Label(r, text=_("İmza, fotoğraf, logo gibi metin olmayan yerler için"), style="Muted.TLabel").pack(side="left")
        r = _row(f)
        ttk.Label(r, text=_("Kutu rengi"), style="Section.TLabel").pack(side="left")
        ttk.Radiobutton(r, text=_("Siyah"), value="black", variable=self.fill).pack(side="left", padx=(12, 0))
        ttk.Radiobutton(r, text=_("Beyaz (iz bırakmaz)"), value="white", variable=self.fill).pack(side="left", padx=(12, 0))
        ttk.Checkbutton(r, text=_("Belge bilgilerini de sil (yazar, başlık…)"), variable=self.meta).pack(
            side="left", padx=(28, 0))

    def describe(self, path, total):
        n = sum(len(v) for v in self.areas.get(path, {}).values())
        return _("{n} alan").format(n=n) if n else "–"

    def pick_areas(self):
        sel = self._selected()
        if not self.items:
            messagebox.showwarning(_("Eksik"), _("Önce PDF ekleyin."))
            return
        it = self.items[sel[0] if sel else 0]
        dlg = AreaDialog(self, it["path"], self.passwords.get(it["path"]), int(it["total"] or 1),
                         self.areas.get(it["path"], {}))
        self.wait_window(dlg)
        if dlg.result is not None:
            self.areas[it["path"]] = dlg.result
            it["info"] = self.describe(it["path"], it["total"])
            self._refresh(keep=sel)

    def clear(self):
        self.areas.clear()
        super().clear()

    def validate(self):
        if not (self.terms.get().strip() or any(v.get() for v in self.pat.values())
                or any(self.areas.get(it["path"]) for it in self.items)):
            return _("Karartılacak kelime yazın, otomatik bul seçeneklerinden birini açın ya da elle alan seçin.")

    def snapshot(self):
        return {"terms": [t for t in self.terms.get().split(",") if t.strip()],
                "patterns": [k for k, v in self.pat.items() if v.get()],
                "areas": {p: dict(a) for p, a in self.areas.items()},
                "fill": (0, 0, 0) if self.fill.get() == "black" else (1, 1, 1), "meta": self.meta.get()}

    def process(self, path, out_dir, ctx, pw, say):
        r = X.redact_pdf(path, out_dir, terms=ctx["terms"], patterns=ctx["patterns"],
                         areas=ctx["areas"].get(path), fill=ctx["fill"], clean_meta=ctx["meta"],
                         password=pw, say=say)
        name = Path(path).name
        if not r.out:
            msg = _("{name}: eşleşme bulunamadı, dosya yazılmadı.").format(name=name)
            if r.no_text:
                msg += _(" (Metin yok; taranmış PDF ise önce OCR uygulayın ya da elle alan seçin.)")
            return [], msg
        detail = ", ".join(f"{k} {v}" for k, v in r.kinds.items() if v)
        return [r.out], _("{name}: {n} yer karartıldı ({detail})").format(name=name, n=r.count, detail=detail)


# ------------------------------------------------------------------ BİLGİ TEMİZLE
class PrivacyTab(BatchTab):
    KEY = "privacy"
    EXTS = (".pdf",) + IMG_EXTS
    DROP_TEXT = _("PDF ya da fotoğrafları buraya sürükleyin\n(yazar, konum, kamera, tarih bilgileri silinir)")
    RUN_TEXT = _("Bilgileri temizle")
    TREE_ROWS = 4
    INFO_HEAD = _("İçindeki bilgiler")
    INFO_WIDTH = 300
    OUT_HINT = _("Çıktı 'dosyaadı_temiz' olur. Resimlerde görüntü yeniden sıkıştırılmaz (kalite kaybı yok).")

    def build_options(self, f):
        self.mode = tk.StringVar(value="all")
        self.attach = tk.BooleanVar(value=False)
        self.js = tk.BooleanVar(value=True)
        self.fields = {k: tk.StringVar() for k in ("title", "author", "subject", "keywords")}
        r = _row(f, (0, 0))
        for text, v in [(_("Tüm bilgileri sil"), "all"), (_("Fotoğraflarda sadece konumu sil"), "gps"),
                        (_("PDF bilgilerini düzenle"), "edit")]:
            ttk.Radiobutton(r, text=text, value=v, variable=self.mode,
                            command=self._mode_changed).pack(side="left", padx=(0, 18))
        self.edit_box = ttk.Frame(f)
        for k, (key, var) in enumerate(self.fields.items()):
            ttk.Label(self.edit_box, text=X.META_FIELDS[key]).grid(row=k // 2, column=(k % 2) * 2, sticky="w",
                                                                   padx=(0, 6), pady=3)
            ttk.Entry(self.edit_box, textvariable=var, width=34).grid(row=k // 2, column=(k % 2) * 2 + 1,
                                                                    sticky="w", padx=(0, 18), pady=3)
        ttk.Button(self.edit_box, text=_("Seçili PDF'ten doldur"), command=self._prefill).grid(
            row=0, column=4, rowspan=2, padx=6)
        self.opt_box = _row(f)
        ttk.Checkbutton(self.opt_box, text=_("PDF'teki ekli dosyaları da sil"), variable=self.attach).pack(side="left")
        ttk.Checkbutton(self.opt_box, text=_("PDF'teki JavaScript'i sil"), variable=self.js).pack(side="left", padx=(18, 0))
        self.hint = ttk.Label(f, style="Muted.TLabel", wraplength=900, justify="left")
        self.hint.pack(anchor="w", pady=(6, 0))
        self._mode_changed()

    def _mode_changed(self):
        m = self.mode.get()
        if m == "edit":
            self.edit_box.pack(fill="x", pady=(8, 0), before=self.opt_box)
        else:
            self.edit_box.pack_forget()
        self.hint.configure(text={
            "all": _("PDF: başlık, yazar, oluşturan program, tarihler, XMP ve önizleme resimleri silinir. "
                     "Fotoğraf: konum, kamera, tarih, açıklama silinir; telefon fotoğrafının yönü korunur."),
            "gps": _("Fotoğraflarda sadece konum (GPS) silinir; kamera ve tarih kalır. PDF'ler tamamen temizlenir."),
            "edit": _("Boş bıraktığınız alan silinir. Fotoğraflarda tüm bilgiler silinir."),
        }[m])

    def _prefill(self):
        sel = self._selected()
        pdfs = [self.items[i] for i in (sel or range(len(self.items))) if self.items[i]["path"].lower().endswith(".pdf")]
        if not pdfs:
            messagebox.showinfo(_("PDF yok"), _("Listede PDF yok."))
            return
        info = X.pdf_info(pdfs[0]["path"], self.passwords.get(pdfs[0]["path"]))["meta"]
        for k, v in self.fields.items():
            v.set(info.get(k, ""))

    def describe(self, path, total):
        if path.lower().endswith(".pdf"):
            info = X.pdf_info(path, self.passwords.get(path))
            parts = [X.META_FIELDS[k] for k in info["meta"]] + info["extra"]
            return ", ".join(parts) if parts else _("temiz")
        return X.image_meta_summary(path)

    def snapshot(self):
        return {"mode": self.mode.get(), "attach": self.attach.get(), "js": self.js.get(),
                "edit": {k: v.get().strip() for k, v in self.fields.items()}}

    def process(self, path, out_dir, ctx, pw, say):
        name = Path(path).name
        if path.lower().endswith(".pdf"):
            edit = ctx["edit"] if ctx["mode"] == "edit" else None
            out = X.clean_pdf(path, out_dir, edit=edit, attachments=ctx["attach"], javascript=ctx["js"],
                              password=pw)
            return [out], _("{name}: temizlendi").format(name=name)
        out, note = X.strip_image_meta(path, out_dir, gps_only=ctx["mode"] == "gps")
        return [out], _("{name}: kalan bilgi → {info}").format(name=name, info=X.image_meta_summary(out)) + (
            f" ({note})" if note else "")


# ------------------------------------------------------------------ SAYFA DÜZENİ
class LayoutTab(BatchTab):
    KEY = "layout"
    RUN_TEXT = _("Uygula")
    TREE_ROWS = 3
    DROP_HEIGHT = 84
    OUT_HINT = _("Asıl dosyanıza dokunulmaz; yeni dosya oluşturulur.")

    def build_options(self, f):
        self.mode = tk.StringVar(value="nup")
        self.per = tk.StringVar(value="2")
        self.border = tk.BooleanVar(value=True)
        self.paper = tk.StringVar(value="A4")
        self.margin = tk.StringVar(value="0")
        self.auto = tk.StringVar(value="auto")
        self.mm = [tk.StringVar(value="10") for _i in range(4)]
        self.pages = tk.StringVar()

        r = _row(f, (0, 0))
        for text, v in [(_("Bir kâğıda birden çok sayfa"), "nup"), (_("Kâğıt boyutuna eşitle"), "fit"),
                        (_("Kenar kırp"), "crop"), (_("Kitapçık"), "booklet")]:
            ttk.Radiobutton(r, text=text, value=v, variable=self.mode,
                            command=self._mode_changed).pack(side="left", padx=(0, 16))
        self.box = ttk.Frame(f)
        self.box.pack(fill="x", pady=(8, 0))
        b = self.boxes = {}

        b["nup"] = ttk.Frame(self.box)
        ttk.Label(b["nup"], text=_("Kâğıt başına"), style="Section.TLabel").pack(side="left")
        ttk.Combobox(b["nup"], textvariable=self.per, values=["2", "4", "6", "8", "9", "16"], width=4,
                     state="readonly").pack(side="left", padx=8)
        ttk.Label(b["nup"], text=_("sayfa")).pack(side="left")
        ttk.Checkbutton(b["nup"], text=_("Sayfa çerçevesi"), variable=self.border).pack(side="left", padx=18)
        ttk.Label(b["nup"], text=_("Çıktı alırken kâğıt tasarrufu"), style="Muted.TLabel").pack(side="left")

        b["fit"] = ttk.Frame(self.box)
        ttk.Label(b["fit"], text=_("Kenar boşluğu (mm)"), style="Section.TLabel").pack(side="left")
        ttk.Spinbox(b["fit"], textvariable=self.margin, from_=0, to=40, width=5).pack(side="left", padx=8)
        ttk.Label(b["fit"], text=_("Farklı boyuttaki sayfalar (ör. taranmış + A4) aynı kâğıda oturur; "
                                   "yatay sayfa yatay kalır"), style="Muted.TLabel").pack(side="left", padx=8)

        b["crop"] = ttk.Frame(self.box)
        ttk.Radiobutton(b["crop"], text=_("Beyaz kenarları otomatik kırp"), value="auto",
                        variable=self.auto).pack(side="left")
        ttk.Radiobutton(b["crop"], text=_("Elle (mm):"), value="mm", variable=self.auto).pack(side="left", padx=(18, 6))
        for lbl, var in zip((_("Üst"), _("Sağ"), _("Alt"), _("Sol")), self.mm):
            ttk.Label(b["crop"], text=lbl).pack(side="left", padx=(8, 3))
            ttk.Spinbox(b["crop"], textvariable=var, from_=0, to=150, width=4).pack(side="left")

        b["booklet"] = ttk.Frame(self.box)
        ttk.Label(b["booklet"], text=_("Yatay kâğıdın her yüzüne 2 sayfa dizilir. Çift taraflı ve 'kısa kenardan "
                                       "çevir' ile yazdırıp ortadan katlayın."), style="Muted.TLabel").pack(side="left")

        r = _row(f)
        self.paper_lbl = ttk.Label(r, text=_("Kâğıt"), style="Section.TLabel")
        self.paper_lbl.pack(side="left")
        self.paper_cb = ttk.Combobox(r, textvariable=self.paper, values=list(X.PAPERS), width=7, state="readonly")
        self.paper_cb.pack(side="left", padx=(8, 24))
        self.pages_lbl = ttk.Label(r, text=_("Sayfalar"), style="Section.TLabel")
        self.pages_lbl.pack(side="left")
        self.pages_e = ttk.Entry(r, textvariable=self.pages, width=16)
        self.pages_e.pack(side="left", padx=8)
        ttk.Label(r, text=_("Boş = hepsi"), style="Muted.TLabel").pack(side="left")
        self._mode_changed()

    def _mode_changed(self):
        m = self.mode.get()
        for k, fr in self.boxes.items():
            fr.pack_forget()
        self.boxes[m].pack(fill="x")
        self.paper_cb.configure(state="disabled" if m == "crop" else "readonly")
        self.pages_e.configure(state="disabled" if m == "booklet" else "normal")

    def validate(self):
        try:
            float(self.margin.get())
            [float(v.get()) for v in self.mm]
        except ValueError:
            return _("Kenar ölçüleri sayı olmalı.")

    def snapshot(self):
        return {"mode": self.mode.get(), "per": int(self.per.get()), "border": self.border.get(),
                "paper": self.paper.get(), "margin": float(self.margin.get()),
                "auto": self.auto.get() == "auto", "mm": [float(v.get()) for v in self.mm],
                "pages": self.pages.get().strip()}

    def process(self, path, out_dir, ctx, pw, say):
        say(_("Düzenleniyor: {name}").format(name=Path(path).name))
        m = ctx["mode"]
        if m == "nup":
            return [X.nup_pdf(path, out_dir, ctx["per"], ctx["paper"], ctx["pages"], ctx["border"], pw)]
        if m == "fit":
            return [X.fit_paper_pdf(path, out_dir, ctx["paper"], ctx["margin"], ctx["pages"], pw)]
        if m == "crop":
            return [X.crop_pdf(path, out_dir, auto=ctx["auto"], margins_mm=ctx["mm"], ranges=ctx["pages"],
                               password=pw)]
        return [X.booklet_pdf(path, out_dir, ctx["paper"], pw)]


# ------------------------------------------------------------------ İÇERİK ÇIKAR
class ExtractTab(BatchTab):
    KEY = "extract"
    RUN_TEXT = _("Çıkar")
    OUT_HINT = _("Resimler 'dosyaadı_resimler', ekler 'dosyaadı_ekler' klasörüne; tablolar 'dosyaadı_tablolar.xlsx' olur.")

    def build_options(self, f):
        self.images = tk.BooleanVar(value=True)
        self.tables = tk.BooleanVar(value=False)
        self.attach = tk.BooleanVar(value=False)
        self.min_px = tk.StringVar(value="48")
        self.pages = tk.StringVar()
        r = _row(f, (0, 0))
        ttk.Checkbutton(r, text=_("Gömülü resimler (orijinal kalitede)"), variable=self.images).pack(side="left")
        ttk.Label(r, text=_("en az")).pack(side="left", padx=(14, 4))
        ttk.Spinbox(r, textvariable=self.min_px, from_=1, to=2000, width=5).pack(side="left")
        ttk.Label(r, text=_("px (küçük simgeleri atlar)"), style="Muted.TLabel").pack(side="left", padx=4)
        r = _row(f)
        ttk.Checkbutton(r, text=_("Tablolar → Excel (.xlsx)"), variable=self.tables).pack(side="left")
        ttk.Label(r, text=_("Her tablo ayrı çalışma sayfası; '1.250,50' gibi sayılar sayı olarak aktarılır"),
                  style="Muted.TLabel").pack(side="left", padx=12)
        r = _row(f)
        ttk.Checkbutton(r, text=_("PDF'e ekli dosyalar"), variable=self.attach).pack(side="left")
        r = _row(f)
        ttk.Label(r, text=_("Sayfalar"), style="Section.TLabel").pack(side="left")
        ttk.Entry(r, textvariable=self.pages, width=16).pack(side="left", padx=8)
        ttk.Label(r, text=_("Boş = hepsi (resim ve tablolar için)"), style="Muted.TLabel").pack(side="left")

    def validate(self):
        if not (self.images.get() or self.tables.get() or self.attach.get()):
            return _("Neyi çıkaracağınızı seçin.")
        if not self.min_px.get().isdigit():
            return _("En küçük resim boyutu sayı olmalı.")

    def snapshot(self):
        return {"images": self.images.get(), "tables": self.tables.get(), "attach": self.attach.get(),
                "min_px": int(self.min_px.get()), "pages": self.pages.get().strip()}

    def process(self, path, out_dir, ctx, pw, say):
        outs, notes = [], []
        name = Path(path).name
        jobs = []
        if ctx["images"]:
            jobs.append(("resim", lambda: X.extract_images(path, out_dir, ctx["min_px"], ctx["pages"], pw, say)))
        if ctx["tables"]:
            jobs.append(("tablo", lambda: X.extract_tables(path, out_dir, ctx["pages"], pw, say)))
        if ctx["attach"]:
            jobs.append(("ek", lambda: X.extract_attachments(path, out_dir, pw)))
        for kind, fn in jobs:
            try:
                res = fn()
            except ConvertError as e:
                notes.append(str(e))
                continue
            if kind == "tablo":
                outs.append(res[0])
                notes.append(_("{name}: {n} tablo Excel'e aktarıldı").format(name=name, n=res[1]))
            else:
                outs += res
                msg = _("{name}: {n} resim çıkarıldı") if kind == "resim" else _("{name}: {n} ek çıkarıldı")
                notes.append(msg.format(name=name, n=len(res)))
        return outs, "\n".join(notes)
