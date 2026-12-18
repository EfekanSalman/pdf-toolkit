# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Dönüştür sekmesi: PDF <-> Word / Resim / Metin."""
from __future__ import annotations

import os
import queue
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from tkinterdnd2 import DND_FILES

import converter
import merger
from errors import explain, for_file, password_prompt
from cancel import Cancelled, Token, bind
from i18n import _
from ui_common import DragReorderMixin, DropZone, row_tag, style_tree

PDF = (".pdf",)

# mod -> (başlık, kabul edilen uzantılar, bırakma alanı metni)
MODES = {
    _("PDF → Word (.docx)"): ("pdf2docx", PDF, _("PDF dosyalarını buraya sürükleyin\nWord (.docx) olarak kaydedilecek")),
    _("PDF → Resim (PNG / JPG)"): ("pdf2img", PDF, _("PDF dosyalarını buraya sürükleyin\nher sayfa ayrı resim olacak")),
    _("PDF → Metin (.txt)"): ("pdf2txt", PDF, _("PDF dosyalarını buraya sürükleyin\nmetin dosyası olarak kaydedilecek")),
    _("Resim → PDF"): ("img2pdf", converter.IMAGE_EXTS, _("Resimleri buraya sürükleyin\nhepsi tek bir PDF olacak (sıra önemli)")),
    "Word → PDF": ("word2pdf", converter.WORD_EXTS, _("Word dosyalarını buraya sürükleyin\nPDF olarak kaydedilecek")),
    "Excel → PDF": ("xls2pdf", converter.EXCEL_EXTS, _("Excel dosyalarını buraya sürükleyin\nPDF olarak kaydedilecek")),
    "PowerPoint → PDF": ("ppt2pdf", converter.PPT_EXTS, _("Sunumları buraya sürükleyin\nPDF olarak kaydedilecek")),
    _("iPhone fotoğrafı (HEIC) → JPG"): ("heic2jpg", converter.HEIC_EXTS,
                                          _("HEIC fotoğraflarını buraya sürükleyin\nJPG olarak kaydedilecek")),
}
NEEDS = {"word2pdf": ("word", "Word"), "xls2pdf": ("excel", "Excel"), "ppt2pdf": ("ppt", "PowerPoint")}


class ConvertTab(DragReorderMixin, ttk.Frame):
    def __init__(self, master):
        super().__init__(master, padding=(16, 14))
        self.items: list[dict] = []  # {path, total}
        self.passwords: dict[str, str] = {}
        self.q: queue.Queue = queue.Queue()
        self.busy = False
        self.token = None
        self.mode = tk.StringVar(value=next(iter(MODES)))
        self.out_dir = tk.StringVar(value="")
        self.range_var = tk.StringVar(value="")
        self.fmt = tk.StringVar(value="PNG")
        self.dpi = tk.StringVar(value="150")

        self._build()
        self._setup_drag()
        self._on_mode()

    # ---------- arayüz ----------
    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 12))
        ttk.Label(top, text=_("Dönüştürme türü"), style="Section.TLabel").pack(side="left")
        cb = ttk.Combobox(top, textvariable=self.mode, values=list(MODES), state="readonly",
                          width=32)
        cb.pack(side="left", padx=10)
        cb.bind("<<ComboboxSelected>>", lambda e: self._on_mode())

        self.drop = DropZone(self, "", self.add_files, height=132)
        self.drop.pack(fill="x", pady=(0, 12))

        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True)
        cols = ("no", "name", "info")
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", selectmode="extended", height=5)
        for c, t, w, a in [("no", "#", 40, "center"), ("name", _("Dosya"), 420, "w"),
                           ("info", _("Sayfa"), 100, "center")]:
            self.tree.heading(c, text=t, anchor=a)
            self.tree.column(c, width=w, anchor=a, stretch=(c == "name"))
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        style_tree(self.tree)

        side = ttk.Frame(mid)
        side.pack(side="left", fill="y", padx=(12, 0))
        for text, cmd in [(_("＋  Dosya Ekle"), self.add_files), (_("▲  Yukarı"), lambda: self.move(-1)),
                          (_("▼  Aşağı"), lambda: self.move(1)), (_("✕  Sil"), self.remove_selected),
                          (_("Temizle"), self.clear)]:
            ttk.Button(side, text=text, command=cmd, width=13).pack(fill="x", pady=3)

        # Seçenekler (moda göre değişir)
        self.opts = ttk.Frame(self)
        self.opts.pack(fill="x", pady=(12, 0))
        self.range_box = ttk.Frame(self.opts)
        ttk.Label(self.range_box, text=_("Sayfalar"), style="Section.TLabel").pack(side="left")
        ttk.Entry(self.range_box, textvariable=self.range_var, width=18).pack(side="left", padx=10)
        ttk.Label(self.range_box, text=_("Boş = hepsi.   Örnek: 1-3, 5, 8-"),
                  style="Muted.TLabel").pack(side="left")
        self.img_box = ttk.Frame(self.opts)
        ttk.Label(self.img_box, text=_("Biçim"), style="Section.TLabel").pack(side="left", padx=(24, 0))
        ttk.Combobox(self.img_box, textvariable=self.fmt, values=["PNG", "JPG"], width=6,
                     state="readonly").pack(side="left", padx=8)
        ttk.Label(self.img_box, text=_("Çözünürlük (DPI)"), style="Section.TLabel").pack(side="left", padx=(12, 0))
        ttk.Combobox(self.img_box, textvariable=self.dpi, values=["72", "100", "150", "200", "300", "600"],
                     width=6, state="readonly").pack(side="left", padx=8)

        out = ttk.Frame(self)
        out.pack(fill="x", pady=(12, 0))
        ttk.Label(out, text=_("Kayıt klasörü"), style="Section.TLabel").pack(side="left")
        ttk.Entry(out, textvariable=self.out_dir).pack(side="left", fill="x", expand=True, padx=10)
        ttk.Button(out, text=_("Seç…"), command=self._pick_out).pack(side="left")
        ttk.Button(out, text=_("Sıfırla"), command=lambda: self.out_dir.set("")).pack(side="left", padx=(6, 0))
        self.out_hint = ttk.Label(self, text="", style="Muted.TLabel")
        self.out_hint.pack(anchor="w", pady=(4, 0))

        bottom = ttk.Frame(self)
        bottom.pack(fill="x", pady=(14, 8))
        self.status = tk.StringVar(value="")
        ttk.Label(bottom, textvariable=self.status, style="Muted.TLabel", wraplength=560,
                  justify="left").pack(side="left")
        self.run_btn = ttk.Button(bottom, text=_("Dönüştür"), style="Big.Accent.TButton", command=self.start)
        self.run_btn.pack(side="right")
        self.progress = ttk.Progressbar(self, mode="determinate")
        self.progress.pack(fill="x")

        # Olaylar
        for w in (self.drop, self.tree):
            w.drop_target_register(DND_FILES)
            w.dnd_bind("<<Drop>>", self._on_drop)
        self.drop.dnd_bind("<<DragEnter>>", lambda e: self.drop.set_drag(True))
        self.drop.dnd_bind("<<DragLeave>>", lambda e: self.drop.set_drag(False))
        self.tree.bind("<Delete>", lambda e: self.remove_selected())

    # ---------- mod ----------
    def _key(self) -> str:
        return MODES[self.mode.get()][0]

    def _exts(self):
        return MODES[self.mode.get()][1]

    def _on_mode(self):
        key, exts, text = MODES[self.mode.get()]
        self.drop.set_text(text + "\n" + _("(veya tıklayıp seçin)"))
        # Uyumsuz dosyaları listeden çıkar (PDF modları arasında geçişte liste korunur)
        before = len(self.items)
        self.items = [it for it in self.items if it["path"].lower().endswith(exts)]
        self.range_box.pack_forget()
        self.img_box.pack_forget()
        if key in ("pdf2docx", "pdf2img", "pdf2txt"):
            self.range_box.pack(side="left")
        if key == "pdf2img":
            self.img_box.pack(side="left")
        self.tree.heading("info", text=_("Sayfa") if exts == PDF else "")
        self.out_hint.configure(
            text=_("Boş bırakırsanız dosyalar, kaynak dosyanın yanına kaydedilir.")
            if key != "img2pdf" else _("Kaydet'e basınca dosya adını ve yerini siz seçersiniz.")
        )
        self.status.set("")
        if key in NEEDS and not converter.office_available(NEEDS[key][0]):
            self.status.set(_("⚠ {app} → PDF için Microsoft {app} veya LibreOffice kurulu olmalı.").format(app=NEEDS[key][1]))
        elif key == "heic2jpg" and not converter.register_heif():
            self.status.set(_("⚠ HEIC için: python -m pip install pillow-heif"))
        elif before != len(self.items):
            self.status.set(_("Bu türe uymayan dosyalar listeden çıkarıldı."))
        self._refresh()

    # ---------- ekleme ----------
    def _on_drop(self, event):
        self.drop.set_drag(False)
        self._add_paths(self.tk.splitlist(event.data))

    def add_files(self):
        exts = self._exts()
        pat = " ".join("*" + e for e in exts)
        paths = filedialog.askopenfilenames(
            title=_("Dosya seç"), filetypes=[(_("Desteklenen dosyalar"), pat), (_("Tümü"), "*.*")])
        self._add_paths(paths)

    def add_paths(self, paths):
        self._add_paths(paths)

    def _add_paths(self, paths):
        exts = self._exts()
        expanded: list[str] = []
        for p in paths:
            p = os.path.normpath(p)
            if os.path.isdir(p):
                expanded += sorted(os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith(exts))
            else:
                expanded.append(p)
        skipped = [Path(p).name for p in expanded if not p.lower().endswith(exts)]
        for p in expanded:
            if p.lower().endswith(exts):
                self._try_add(p)
        if skipped:
            messagebox.showwarning(_("Bu türe uymuyor"), _("Atlandı:") + "\n" + "\n".join(skipped))
        self._refresh()

    def _try_add(self, path: str):
        total = ""
        if self._exts() == PDF:
            pw = self.passwords.get(path)
            while True:
                try:
                    total = merger.page_count(path, pw)
                    break
                except merger.PasswordRequired as pwe:
                    pw = simpledialog.askstring(_("Şifreli PDF"), password_prompt(pwe, Path(path).name),
                                                show="*", parent=self)
                    if pw is None:
                        return
                except merger.MergeError as e:
                    messagebox.showerror(_("Hata"), str(e))
                    return
            if pw:
                self.passwords[path] = pw
        self.items.append({"path": path, "total": total})

    # ---------- liste ----------
    def _refresh(self, keep=None):
        self.tree.delete(*self.tree.get_children())
        for i, it in enumerate(self.items):
            self.tree.insert("", "end", iid=str(i), tags=(row_tag(i),),
                             values=(i + 1, Path(it["path"]).name, it["total"]))
        if keep:
            self.tree.selection_set([str(i) for i in keep if i < len(self.items)])
        if not self.status.get().startswith(("⚠", _("Bu türe uymayan dosyalar listeden çıkarıldı."))):
            self.status.set(_("{n} dosya").format(n=len(self.items)) if self.items else "")

    def _selected(self):
        return sorted(int(i) for i in self.tree.selection())

    def remove_selected(self):
        for i in reversed(self._selected()):
            del self.items[i]
        self._refresh()

    def move(self, d):
        sel = self._selected()
        if not sel or (d < 0 and sel[0] == 0) or (d > 0 and sel[-1] == len(self.items) - 1):
            return
        for i in (sel if d < 0 else reversed(sel)):
            self.items[i], self.items[i + d] = self.items[i + d], self.items[i]
        self._refresh(keep=[i + d for i in sel])

    def clear(self):
        self.items.clear()
        self.status.set("")
        self._refresh()

    def _pick_out(self):
        d = filedialog.askdirectory(title=_("Kayıt klasörü seç"))
        if d:
            self.out_dir.set(os.path.normpath(d))

    # ---------- dönüştürme ----------
    def start(self):
        if self.busy:
            return
        if not self.items:
            messagebox.showwarning(_("Eksik"), _("Önce dosya ekleyin."))
            return
        key = self._key()
        ranges = self.range_var.get().strip()
        fixed_out = self.out_dir.get().strip() or None
        if fixed_out and not os.path.isdir(fixed_out):
            messagebox.showerror(_("Hata"), _("Seçilen kayıt klasörü bulunamadı."))
            return

        img_pdf_out = None
        if key == "img2pdf":
            img_pdf_out = filedialog.asksaveasfilename(
                title=_("PDF'i kaydet"), defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
                initialdir=fixed_out or str(Path(self.items[0]["path"]).parent),
                initialfile=_("resimler.pdf"))
            if not img_pdf_out:
                return
            img_pdf_out = os.path.normpath(img_pdf_out)

        jobs = [(it["path"], fixed_out or str(Path(it["path"]).parent)) for it in self.items]
        paths = [it["path"] for it in self.items]
        pws = dict(self.passwords)
        fmt, dpi = self.fmt.get().lower(), int(self.dpi.get())

        self.busy = True
        token = self.token = Token()
        self.run_btn.configure(text=_("✕  İptal"), command=self.cancel)
        self.progress.configure(value=0, maximum=max(len(jobs), 1))
        self.status.set(_("Dönüştürülüyor… (büyük dosyalarda birkaç dakika sürebilir)"))

        def work():
            results, errors, cancelled = [], [], False
            with bind(token):
                try:
                    self._convert_all(key, jobs, paths, img_pdf_out, pws, ranges, fmt, dpi, results, errors, token)
                except Cancelled:
                    cancelled = True
            self.q.put(("done", (results, errors, cancelled)))

        threading.Thread(target=work, daemon=True).start()
        self.after(100, self._poll)

    def _convert_all(self, key, jobs, paths, img_pdf_out, pws, ranges, fmt, dpi, results, errors, token):
        """Seçilen dönüştürmeyi çalıştırır (iş parçacığında); iptalde Cancelled fırlatır."""
        if key == "img2pdf":
            try:
                results.append(converter.images_to_pdf(paths, img_pdf_out))
            except Cancelled:
                raise
            except Exception as e:
                errors.append(explain(e))
            self.q.put(("p", 1))
        else:
            for i, (p, out_dir) in enumerate(jobs):
                if token.is_set():
                    raise Cancelled()
                try:
                    if key == "pdf2docx":
                        results.append(converter.pdf_to_docx(p, out_dir, pws.get(p), ranges))
                    elif key == "pdf2img":
                        results += converter.pdf_to_images(p, out_dir, fmt, dpi, pws.get(p), ranges)
                    elif key == "pdf2txt":
                        results.append(converter.pdf_to_text(p, out_dir, pws.get(p), ranges))
                    elif key == "word2pdf":
                        results.append(converter.docx_to_pdf(p, out_dir))
                    elif key in ("xls2pdf", "ppt2pdf"):
                        results.append(converter.office_to_pdf(p, out_dir))
                    elif key == "heic2jpg":
                        results.append(converter.heic_to_jpg(p, out_dir))
                except Cancelled:
                    raise
                except Exception as e:
                    errors.append(for_file(e, Path(p).name))
                self.q.put(("p", i + 1))

    def cancel(self):
        """Dönüştürmeyi durdurur: geçerli adım biter bitmez durur, yarım dosya bırakmaz."""
        if self.busy and self.token:
            self.token.set()
            self.run_btn.state(["disabled"])
            self.status.set(_("İptal ediliyor… (geçerli adım bitince durur)"))

    def _poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "p":
                    self.progress.configure(value=val)
                    continue
                self.busy = False
                self.token = None
                self.run_btn.configure(text=_("Dönüştür"), command=self.start)
                self.run_btn.state(["!disabled"])
                results, errors, cancelled = val
                if cancelled:
                    self.status.set(_("İptal edildi: {n} çıktı tamamlanmıştı.").format(n=len(results)))
                    if errors:
                        messagebox.showerror(_("Bazı dosyalar çevrilemedi"), "\n\n".join(errors))
                    return
                self.status.set(_("Bitti: {n} çıktı").format(n=len(results))
                                + (_(", {n} hata").format(n=len(errors)) if errors else ""))
                if errors:
                    messagebox.showerror(_("Bazı dosyalar çevrilemedi"), "\n\n".join(errors))
                if results and messagebox.askyesno(
                        _("Bitti"), _("{n} dosya oluşturuldu.\n\nKlasörde göstereyim mi?").format(n=len(results))):
                    subprocess.Popen(["explorer", "/select,", os.path.normpath(results[0])])
                return
        except queue.Empty:
            pass
        self.after(100, self._poll)
