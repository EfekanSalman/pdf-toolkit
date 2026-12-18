# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ortak 'dosya listesi + seçenekler + başlat' sekmesi iskeleti.

Alt sınıf: build_options(parent), validate(), snapshot(), process(...) yazar.
process bir iş parçacığında çalışır; Tk değişkenlerine dokunmaz (snapshot kullanır).
"""
from __future__ import annotations

import os
import queue
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Optional

from tkinterdnd2 import DND_FILES

import merger
from errors import for_file, password_prompt
from cancel import Cancelled, Token, bind
from i18n import _
from ui_common import DragReorderMixin, DropZone, human_size, row_tag, style_tree


class BatchTab(DragReorderMixin, ttk.Frame):
    KEY = ""
    EXTS: tuple = (".pdf",)
    DROP_TEXT = _("PDF dosyalarını buraya sürükleyin\n(veya tıklayıp seçin)")
    RUN_TEXT = _("Başlat")
    ASK_PDF = True  # girişler PDF: sayfa sayısını oku, şifreliyse sor
    TREE_ROWS = 4
    DROP_HEIGHT = 96
    OUT_HINT = _("Boş bırakırsanız çıktı, kaynak dosyanın yanına kaydedilir.")
    INFO_HEAD = None  # bilgi sütunu başlığı (None: PDF ise "Sayfa")
    INFO_WIDTH = 70

    def __init__(self, master):
        super().__init__(master, padding=(16, 14))
        self.items: list[dict] = []  # {path, total, size}
        self.passwords: dict[str, str] = {}
        self.q: queue.Queue = queue.Queue()
        self.busy = False
        self.token = None
        self.out_dir = tk.StringVar(value="")
        self._build()
        self._setup_events()
        self.on_ready()

    # ----- alt sınıfların ezeceği kancalar -----
    def build_options(self, parent: ttk.Frame):
        pass

    def on_ready(self):
        pass

    def validate(self) -> Optional[str]:
        return None

    def snapshot(self) -> dict:
        return {}

    def process(self, path: str, out_dir: str, ctx: dict, password: Optional[str], say):
        """Çıktı yollarının listesini (ya da (liste, not)) döner."""
        raise NotImplementedError

    def describe(self, path: str, total) -> str:
        """Listede 'bilgi' sütununda gösterilecek metin."""
        return str(total)

    # ----- arayüz -----
    def _build(self):
        self.drop = DropZone(self, self.DROP_TEXT, self.add_files, height=self.DROP_HEIGHT)
        self.drop.pack(fill="x", pady=(0, 10))

        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True)
        cols = ("no", "name", "size", "pages")
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", selectmode="extended",
                                 height=self.TREE_ROWS)
        for c, t, w, a in [("no", "#", 44, "center"), ("name", _("Dosya"), 420, "w"),
                           ("size", _("Boyut"), 90, "e"),
                           ("pages", self.INFO_HEAD if self.INFO_HEAD is not None
                            else (_("Sayfa") if self.ASK_PDF else ""), self.INFO_WIDTH, "center")]:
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
            ttk.Button(side, text=text, command=cmd, width=13).pack(fill="x", pady=2)

        self.opts = ttk.Frame(self)
        self.opts.pack(fill="x", pady=(10, 0))
        self.build_options(self.opts)

        out = ttk.Frame(self)
        out.pack(fill="x", pady=(10, 0))
        ttk.Label(out, text=_("Kayıt klasörü"), style="Section.TLabel").pack(side="left")
        ttk.Entry(out, textvariable=self.out_dir).pack(side="left", fill="x", expand=True, padx=10)
        ttk.Button(out, text=_("Seç…"), command=self._pick_out).pack(side="left")
        ttk.Button(out, text=_("Sıfırla"), command=lambda: self.out_dir.set("")).pack(side="left", padx=(6, 0))
        ttk.Label(self, text=self.OUT_HINT, style="Muted.TLabel").pack(anchor="w", pady=(3, 0))

        bottom = ttk.Frame(self)
        bottom.pack(fill="x", pady=(10, 6))
        self.status = tk.StringVar(value="")
        ttk.Label(bottom, textvariable=self.status, style="Muted.TLabel", wraplength=620,
                  justify="left").pack(side="left")
        self.run_btn = ttk.Button(bottom, text=self.RUN_TEXT, style="Big.Accent.TButton",
                                  command=self.start)
        self.run_btn.pack(side="right")
        self.progress = ttk.Progressbar(self, mode="determinate")
        self.progress.pack(fill="x")

    def _setup_events(self):
        for w in (self.drop, self.tree):
            w.drop_target_register(DND_FILES)
            w.dnd_bind("<<Drop>>", self._on_drop)
        self.drop.dnd_bind("<<DragEnter>>", lambda e: self.drop.set_drag(True))
        self.drop.dnd_bind("<<DragLeave>>", lambda e: self.drop.set_drag(False))
        self.tree.bind("<Delete>", lambda e: self.remove_selected())
        self._setup_drag()

    # ----- ekleme -----
    def _on_drop(self, event):
        self.drop.set_drag(False)
        self.add_paths(self.tk.splitlist(event.data))

    def add_files(self):
        pat = " ".join("*" + e for e in self.EXTS)
        paths = filedialog.askopenfilenames(
            title=_("Dosya seç"), filetypes=[(_("Desteklenen dosyalar"), pat), (_("Tümü"), "*.*")])
        self.add_paths(paths)

    def add_paths(self, paths):
        expanded: list[str] = []
        for p in paths:
            p = os.path.normpath(p)
            if os.path.isdir(p):
                expanded += sorted(os.path.join(p, f) for f in os.listdir(p)
                                   if f.lower().endswith(self.EXTS))
            else:
                expanded.append(p)
        skipped = [Path(p).name for p in expanded if not p.lower().endswith(self.EXTS)]
        for p in expanded:
            if p.lower().endswith(self.EXTS):
                self._try_add(p)
        if skipped:
            messagebox.showwarning(_("Bu araca uymuyor"), _("Atlandı:") + "\n" + "\n".join(skipped))
        self._refresh()

    def _try_add(self, path: str):
        total = ""
        if self.ASK_PDF and path.lower().endswith(".pdf"):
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
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        try:
            info = self.describe(path, total)
        except Exception:
            info = str(total)
        self.items.append({"path": path, "total": total, "size": size, "info": info})

    # ----- liste -----
    def _refresh(self, keep=None):
        self.tree.delete(*self.tree.get_children())
        for i, it in enumerate(self.items):
            self.tree.insert("", "end", iid=str(i), tags=(row_tag(i),),
                             values=(i + 1, Path(it["path"]).name, human_size(it["size"]),
                                     it.get("info", it["total"])))
        if keep:
            self.tree.selection_set([str(i) for i in keep if i < len(self.items)])
        if not self.busy:
            self.status.set(_("{n} dosya").format(n=len(self.items)) if self.items else _("Başlamak için dosya ekleyin."))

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
        self._refresh()

    def _pick_out(self):
        d = filedialog.askdirectory(title=_("Kayıt klasörü seç"))
        if d:
            self.out_dir.set(os.path.normpath(d))

    # ----- çalıştırma -----
    def start(self):
        if self.busy:
            return
        if not self.items:
            messagebox.showwarning(_("Eksik"), _("Önce dosya ekleyin."))
            return
        err = self.validate()
        if err:
            messagebox.showwarning(_("Eksik ya da hatalı"), err)
            return
        fixed = self.out_dir.get().strip() or None
        if fixed and not os.path.isdir(fixed):
            messagebox.showerror(_("Hata"), _("Seçilen kayıt klasörü bulunamadı."))
            return
        ctx = self.snapshot()
        jobs = [(it["path"], fixed or str(Path(it["path"]).parent)) for it in self.items]
        pws = dict(self.passwords)

        self.busy = True
        token = self.token = Token()
        self.run_btn.configure(text=_("✕  İptal"), command=self.cancel)
        self.progress.configure(value=0, maximum=len(jobs))
        self.status.set(_("Çalışıyor… (büyük dosyalarda birkaç dakika sürebilir)"))

        def say(text):
            self.q.put(("say", text))

        def work():
            results, errors, notes, cancelled = [], [], [], False
            with bind(token):
                for i, (p, od) in enumerate(jobs):
                    if token.is_set():
                        cancelled = True
                        break
                    try:
                        res = self.process(p, od, ctx, pws.get(p), say)
                        outs, note = res if isinstance(res, tuple) else (res, None)
                        results += list(outs)
                        if note:
                            notes.append(note)
                    except Cancelled:
                        cancelled = True
                        break
                    except Exception as e:
                        errors.append(for_file(e, Path(p).name))
                    self.q.put(("p", i + 1))
            self.q.put(("done", (results, errors, notes, cancelled)))

        threading.Thread(target=work, daemon=True).start()
        self.after(100, self._poll)

    def _poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "p":
                    self.progress.configure(value=val)
                elif kind == "say":
                    self.status.set(val)
                else:
                    self._finish(*val)
                    return
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def cancel(self):
        """İşi durdurur: geçerli adım biter bitmez durur, yarım dosya bırakmaz."""
        if self.busy and self.token:
            self.token.set()
            self.run_btn.state(["disabled"])
            self.status.set(_("İptal ediliyor… (geçerli adım bitince durur)"))

    def _finish(self, results, errors, notes, cancelled=False):
        self.busy = False
        self.token = None
        self.run_btn.configure(text=self.RUN_TEXT, command=self.start)
        self.run_btn.state(["!disabled"])
        if cancelled:
            self.status.set(_("İptal edildi: {n} çıktı tamamlanmıştı.").format(n=len(results)))
            if errors:
                messagebox.showerror(_("Bazı dosyalar işlenemedi"), "\n\n".join(errors))
            return
        self.status.set(_("Bitti: {n} çıktı").format(n=len(results)) + (_(", {n} hata").format(n=len(errors)) if errors else ""))
        if errors:
            messagebox.showerror(_("Bazı dosyalar işlenemedi"), "\n\n".join(errors))
        if results or notes:
            msg = (_("{n} dosya oluşturuldu.").format(n=len(results)) if results else _("Dosya oluşturulmadı."))
            if notes:
                msg += "\n\n" + "\n".join(notes)
            if results:
                if messagebox.askyesno(_("Bitti"), msg + "\n\n" + _("Klasörde göstereyim mi?")):
                    subprocess.Popen(["explorer", "/select,", os.path.normpath(results[0])])
            else:
                messagebox.showinfo(_("Bitti"), msg)
