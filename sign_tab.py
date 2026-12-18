# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""İmza sekmesi: PDF sayfasına görsel imza/damga yerleştir (resim seç ya da fareyle çiz).

Not: Bu görsel bir imzadır; kriptografik (e-imza / dijital sertifika) imza değildir.
"""
from __future__ import annotations

import io
import os
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageDraw, ImageTk
from tkinterdnd2 import DND_FILES

import converter
import merger
import pdftools
from errors import explain, password_prompt
from i18n import _
from ui_common import DropZone, on_theme, pal

PREVIEW_W = 440


def trim_png(img: Image.Image) -> bytes:
    """Saydam kenarları kırp, PNG bayt olarak ver."""
    img = img.convert("RGBA")
    box = img.getchannel("A").getbbox()
    if box:
        img = img.crop(box)
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def whiten_to_alpha(img: Image.Image, threshold: int = 225) -> Image.Image:
    """Beyaza yakın pikselleri saydam yapar (kağıda atılmış imza fotoğrafı için)."""
    img = img.convert("RGBA")
    px = img.load()
    for y in range(img.height):
        for x in range(img.width):
            r, g, b, a = px[x, y]
            if min(r, g, b) >= threshold:
                px[x, y] = (r, g, b, 0)
    return img


class DrawDialog(tk.Toplevel):
    """Fareyle imza çizme penceresi. .result = PNG baytları (Tamam) ya da None."""

    def __init__(self, parent):
        super().__init__(parent)
        self.title(_("İmzanızı çizin"))
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.result = None
        self.strokes: list[list[tuple[int, int]]] = []
        self.color = tk.StringVar(value=_("Lacivert"))
        self.width = tk.IntVar(value=3)
        self.canvas = tk.Canvas(self, width=560, height=220, bg="white", highlightthickness=1,
                                highlightbackground="#999", cursor="pencil")
        self.canvas.pack(padx=14, pady=(14, 8))
        bar = ttk.Frame(self, padding=(14, 0, 14, 12))
        bar.pack(fill="x")
        ttk.Label(bar, text=_("Renk")).pack(side="left")
        ttk.Combobox(bar, textvariable=self.color, values=list(self.COLORS), state="readonly",
                     width=9).pack(side="left", padx=(6, 14))
        ttk.Label(bar, text=_("Kalınlık")).pack(side="left")
        ttk.Spinbox(bar, textvariable=self.width, from_=1, to=12, width=4).pack(side="left", padx=6)
        ttk.Button(bar, text=_("Temizle"), command=self.clear).pack(side="left", padx=14)
        ttk.Button(bar, text=_("Tamam"), style="Accent.TButton", command=self.ok).pack(side="right")
        ttk.Button(bar, text=_("Vazgeç"), command=self.destroy).pack(side="right", padx=8)
        self.canvas.bind("<ButtonPress-1>", self._down)
        self.canvas.bind("<B1-Motion>", self._move)
        self.grab_set()

    COLORS = {_("Lacivert"): (15, 35, 130), _("Siyah"): (0, 0, 0), _("Mavi"): (20, 80, 220), _("Kırmızı"): (190, 20, 20)}

    def _down(self, e):
        self.strokes.append([(e.x, e.y)])

    def _move(self, e):
        s = self.strokes[-1]
        x0, y0 = s[-1]
        self.canvas.create_line(x0, y0, e.x, e.y, width=self.width.get(), capstyle="round",
                                fill="#%02x%02x%02x" % self.COLORS[self.color.get()])
        s.append((e.x, e.y))

    def clear(self):
        self.canvas.delete("all")
        self.strokes.clear()

    def ok(self):
        if not any(len(s) > 1 for s in self.strokes):
            messagebox.showwarning(_("Boş"), _("Önce bir şeyler çizin."), parent=self)
            return
        k = 3  # yüksek çözünürlükte yeniden çiz
        img = Image.new("RGBA", (560 * k, 220 * k), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        col = self.COLORS[self.color.get()] + (255,)
        w = self.width.get() * k
        for s in self.strokes:
            pts = [(x * k, y * k) for x, y in s]
            if len(pts) > 1:
                d.line(pts, fill=col, width=w, joint="curve")
            for x, y in (pts[0], pts[-1]):
                d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=col)
        self.result = trim_png(img)
        self.destroy()


class SignTab(ttk.Frame):
    KEY = "sign"

    def __init__(self, master):
        super().__init__(master, padding=(16, 14))
        self.pdf: str | None = None
        self.pw: str | None = None
        self.npages = 0
        self.sig: Image.Image | None = None   # RGBA
        self.sig_png: bytes | None = None
        self.page_img: ImageTk.PhotoImage | None = None
        self.sig_photo: ImageTk.PhotoImage | None = None
        self.center = (0.75, 0.88)            # sayfa oranı
        self.page_wh = (1.0, 1.0)             # sayfa pt
        self.prev_size = (PREVIEW_W, 600)
        self.page_no = tk.IntVar(value=1)
        self.width_pct = tk.IntVar(value=24)
        self.target = tk.StringVar(value="this")
        self.pages_text = tk.StringVar()
        self.whiten = tk.BooleanVar(value=True)
        self._build()
        on_theme(self._redraw)

    # ---------- arayüz ----------
    def _build(self):
        left = ttk.Frame(self)
        left.pack(side="left", fill="y", padx=(0, 16))
        self.drop = DropZone(left, _("PDF'i buraya sürükleyin\n(veya tıklayıp seçin)"), self.open_dialog, height=84)
        self.drop.pack(fill="x")
        self.drop.configure(width=300)
        self.drop.drop_target_register(DND_FILES)
        self.drop.dnd_bind("<<Drop>>", lambda e: (self.drop.set_drag(False),
                                                  self.add_paths(self.tk.splitlist(e.data))))
        self.drop.dnd_bind("<<DragEnter>>", lambda e: self.drop.set_drag(True))
        self.drop.dnd_bind("<<DragLeave>>", lambda e: self.drop.set_drag(False))
        self.file_lbl = ttk.Label(left, text=_("PDF seçilmedi"), style="Muted.TLabel", wraplength=300)
        self.file_lbl.pack(anchor="w", pady=(6, 10))

        ttk.Label(left, text=_("İmza"), style="Section.TLabel").pack(anchor="w")
        r = ttk.Frame(left)
        r.pack(fill="x", pady=(4, 0))
        ttk.Button(r, text=_("Resim seç…"), command=self.pick_image).pack(side="left")
        ttk.Button(r, text=_("✎ Çiz…"), command=self.draw).pack(side="left", padx=8)
        ttk.Checkbutton(left, text=_("Resimdeki beyaz arka planı şeffaf yap"), variable=self.whiten,
                        command=self._reload_image).pack(anchor="w", pady=(8, 0))
        self.sig_lbl = ttk.Label(left, text=_("Henüz imza yok"), style="Muted.TLabel")
        self.sig_lbl.pack(anchor="w", pady=(4, 0))

        ttk.Label(left, text=_("Boyut (sayfa genişliğinin %'si)"), style="Section.TLabel").pack(anchor="w", pady=(14, 0))
        r = ttk.Frame(left)
        r.pack(fill="x")
        ttk.Scale(r, from_=5, to=70, variable=self.width_pct, command=lambda v: self._on_size()).pack(
            side="left", fill="x", expand=True)
        self.size_lbl = ttk.Label(r, text=_("%{n}").format(n=24), width=5)
        self.size_lbl.pack(side="left", padx=6)

        ttk.Label(left, text=_("Uygulanacak sayfalar"), style="Section.TLabel").pack(anchor="w", pady=(14, 2))
        for text, v in [(_("Sadece şu an gösterilen sayfa"), "this"), (_("Tüm sayfalar"), "all"),
                        (_("Son sayfa"), "last"), (_("Belirli sayfalar:"), "custom")]:
            ttk.Radiobutton(left, text=text, value=v, variable=self.target).pack(anchor="w")
        ttk.Entry(left, textvariable=self.pages_text, width=22).pack(anchor="w", padx=(22, 0), pady=(2, 0))

        ttk.Label(left, text=_("Bu görsel bir imzadır; sertifikalı\ne-imza (dijital imza) değildir."),
                  style="Muted.TLabel").pack(anchor="w", pady=(14, 0))
        self.status = tk.StringVar(value="")
        ttk.Label(left, textvariable=self.status, style="Muted.TLabel", wraplength=300).pack(anchor="w", pady=(6, 0))
        ttk.Button(left, text=_("İmzala ve kaydet"), style="Big.Accent.TButton", command=self.save).pack(
            fill="x", pady=(8, 0))

        right = ttk.Frame(self)
        right.pack(side="left", fill="both", expand=True)
        nav = ttk.Frame(right)
        nav.pack(fill="x", pady=(0, 6))
        ttk.Button(nav, text="◀", width=3, command=lambda: self.goto(self.page_no.get() - 1)).pack(side="left")
        self.page_lbl = ttk.Label(nav, text=_("Sayfa – / –"), width=14, anchor="center")
        self.page_lbl.pack(side="left", padx=6)
        ttk.Button(nav, text="▶", width=3, command=lambda: self.goto(self.page_no.get() + 1)).pack(side="left")
        ttk.Label(nav, text=_("İmzayı yerleştirmek için sayfaya tıklayın ya da sürükleyin"), style="Muted.TLabel").pack(
            side="left", padx=14)
        self.canvas = tk.Canvas(right, width=PREVIEW_W, height=620, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<ButtonPress-1>", self._place)
        self.canvas.bind("<B1-Motion>", self._place)
        self.canvas.bind("<Configure>", lambda e: self._redraw())

    # ---------- PDF ----------
    def open_dialog(self):
        p = filedialog.askopenfilename(title=_("PDF seç"), filetypes=[("PDF", "*.pdf")])
        if p:
            self.add_paths([p])

    def add_paths(self, paths):
        pdfs = [p for p in paths if p.lower().endswith(".pdf")]
        if not pdfs:
            return
        path = os.path.normpath(pdfs[0])
        pw = None
        while True:
            try:
                n = merger.page_count(path, pw)
                break
            except merger.PasswordRequired as pwe:
                pw = simpledialog.askstring(_("Şifreli PDF"), password_prompt(pwe, Path(path).name), show="*", parent=self)
                if pw is None:
                    return
            except merger.MergeError as e:
                messagebox.showerror(_("Hata"), str(e))
                return
        self.pdf, self.pw, self.npages = path, pw, n
        self.file_lbl.configure(text=_("{name}  •  {n} sayfa").format(name=Path(path).name, n=n))
        self.page_no.set(1)
        self._render_page()

    def goto(self, n):
        if self.pdf and 1 <= n <= self.npages:
            self.page_no.set(n)
            self._render_page()

    def _render_page(self):
        w = max(self.canvas.winfo_width(), 200)
        h = max(self.canvas.winfo_height(), 300)
        png, pw_, ph_ = pdftools.render_page_png(self.pdf, self.page_no.get() - 1, min(PREVIEW_W + 120, w - 4), self.pw)
        self.page_wh = (pw_, ph_)
        img = Image.open(io.BytesIO(png))
        if img.height > h - 4:  # yüksekliğe sığdır
            img = img.resize((int(img.width * (h - 4) / img.height), h - 4))
        self.page_img = ImageTk.PhotoImage(img)
        self.prev_size = (img.width, img.height)
        self.page_lbl.configure(text=_("Sayfa {p} / {n}").format(p=self.page_no.get(), n=self.npages))
        self._redraw()

    # ---------- imza ----------
    def pick_image(self):
        p = filedialog.askopenfilename(title=_("İmza resmi"), filetypes=[(_("Resim"), "*.png *.jpg *.jpeg *.bmp *.webp")])
        if not p:
            return
        try:
            self._raw = Image.open(p)
            self._raw.load()
        except Exception as e:
            messagebox.showerror(_("Hata"), _("Resim açılamadı: {e}").format(e=e))
            return
        self._reload_image()

    def _reload_image(self):
        raw = getattr(self, "_raw", None)
        if raw is None:
            return
        img = whiten_to_alpha(raw) if self.whiten.get() else raw.convert("RGBA")
        self._set_sig(trim_png(img))

    def draw(self):
        dlg = DrawDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            self._raw = None
            self._set_sig(dlg.result)

    def _set_sig(self, png: bytes):
        self.sig_png = png
        self.sig = Image.open(io.BytesIO(png)).convert("RGBA")
        self.sig_lbl.configure(text=_("İmza hazır ({w}×{h})").format(w=self.sig.width, h=self.sig.height))
        self._redraw()

    def _on_size(self):
        self.size_lbl.configure(text=_("%{n}").format(n=int(self.width_pct.get())))
        self._redraw()

    # ---------- önizleme ----------
    def _redraw(self):
        try:
            c = self.canvas
            c.delete("all")
            c.configure(bg=pal()["bg"])
            if not self.page_img:
                c.create_text(c.winfo_width() / 2, 120, text=_("Önizleme için PDF seçin"),
                              fill=pal()["muted"], font=("Segoe UI", 11))
                return
            c.create_image(2, 2, image=self.page_img, anchor="nw")
            if self.sig:
                pw_, ph_ = self.prev_size
                w = max(8, int(pw_ * self.width_pct.get() / 100))
                h = max(4, int(w * self.sig.height / self.sig.width))
                self.sig_photo = ImageTk.PhotoImage(self.sig.resize((w, h), Image.LANCZOS))
                cx = 2 + min(max(self.center[0] * pw_, w / 2), pw_ - w / 2)
                cy = 2 + min(max(self.center[1] * ph_, h / 2), ph_ - h / 2)
                c.create_image(cx, cy, image=self.sig_photo)
                c.create_rectangle(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, outline=pal()["accent"],
                                   dash=(4, 3))
        except tk.TclError:
            pass

    def _place(self, e):
        if not self.page_img:
            return
        pw_, ph_ = self.prev_size
        self.center = (min(max((e.x - 2) / pw_, 0), 1), min(max((e.y - 2) / ph_, 0), 1))
        self._redraw()

    # ---------- kaydet ----------
    def save(self):
        if not self.pdf:
            messagebox.showwarning(_("Eksik"), _("Önce bir PDF seçin."))
            return
        if not self.sig_png:
            messagebox.showwarning(_("Eksik"), _("Önce bir imza resmi seçin ya da çizin."))
            return
        t = self.target.get()
        pages = {"this": str(self.page_no.get()), "all": "", "last": str(self.npages),
                 "custom": self.pages_text.get().strip()}[t]
        if t == "custom" and not pages:
            messagebox.showwarning(_("Eksik"), _("Sayfa numaralarını yazın (örn: 1, 3-4)."))
            return
        out_dir = str(Path(self.pdf).parent)
        try:
            self.configure(cursor="watch")
            self.update_idletasks()
            out = pdftools.add_image(self.pdf, out_dir, self.sig_png, self.center,
                                     self.width_pct.get() / 100, pages, self.pw)
        except Exception as e:
            messagebox.showerror(_("Hata"), explain(e, Path(self.pdf).name))
            return
        finally:
            self.configure(cursor="")
        self.status.set(_("Kaydedildi: {name}").format(name=Path(out).name))
        if messagebox.askyesno(_("Bitti"), _("İmzalı PDF kaydedildi.\n\n{out}\n\nKlasörde göstereyim mi?").format(out=out)):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(out)])
