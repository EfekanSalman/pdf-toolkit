# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Birleştir sekmesi: PDF'leri sürükle-bırak, sırala, sayfa seç, birleştir."""
from __future__ import annotations

import os
import queue
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from tkinterdnd2 import DND_FILES

import merger
from errors import explain, password_prompt
from cancel import Cancelled, Token, bind
from i18n import _
from ui_common import DragReorderMixin, DropZone, human_size, row_tag, style_tree

DROP_TEXT = _("PDF dosyalarını buraya sürükleyip bırakın\nveya tıklayıp seçin")
RANGE_HINT = _("Boş = hepsi.   Örnek: 1-3, 5, 8-")


class MergeTab(DragReorderMixin, ttk.Frame):
    def __init__(self, master):
        super().__init__(master, padding=(16, 14))

        self.items: list[dict] = []  # {path, total, ranges, size}
        self.passwords: dict[str, str] = {}
        self.bookmarks = tk.BooleanVar(value=False)
        self.q: queue.Queue = queue.Queue()
        self.busy = False
        self.token = None

        self._build()
        self._setup_events()

    # ---------- arayüz ----------
    def _build(self):
        self.drop = DropZone(self, DROP_TEXT, self.add_files)
        self.drop.pack(fill="x", pady=(0, 12))

        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True)
        cols = ("no", "name", "size", "total", "pages")
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", selectmode="extended", height=6)
        for c, t, w, a in [
            ("no", "#", 44, "center"),
            ("name", _("Dosya"), 330, "w"),
            ("size", _("Boyut"), 80, "e"),
            ("total", _("Sayfa"), 64, "center"),
            ("pages", _("Alınacak sayfalar"), 150, "center"),
        ]:
            self.tree.heading(c, text=t, anchor=a)
            self.tree.column(c, width=w, anchor=a, stretch=(c == "name"))
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        style_tree(self.tree)

        side = ttk.Frame(mid)
        side.pack(side="left", fill="y", padx=(12, 0))
        for text, cmd in [
            (_("＋  PDF Ekle"), self.add_files),
            (_("▲  Yukarı"), lambda: self.move(-1)),
            (_("▼  Aşağı"), lambda: self.move(1)),
            (_("✕  Sil"), self.remove_selected),
            (_("Temizle"), self.clear),
        ]:
            ttk.Button(side, text=text, command=cmd, width=13).pack(fill="x", pady=3)

        pr = ttk.Frame(self)
        pr.pack(fill="x", pady=(12, 0))
        ttk.Label(pr, text=_("Seçili dosyadan alınacak sayfalar"), style="Section.TLabel").pack(side="left")
        self.range_var = tk.StringVar()
        self.range_entry = ttk.Entry(pr, textvariable=self.range_var, width=22, state="disabled")
        self.range_entry.pack(side="left", padx=10)
        self.range_hint = ttk.Label(pr, text=RANGE_HINT, style="Muted.TLabel")
        self.range_hint.pack(side="left")

        ttk.Checkbutton(
            self, text=_("Her dosya için yer imi ekle (dosya adıyla)"),
            variable=self.bookmarks, style="Switch.TCheckbutton",
        ).pack(anchor="w", pady=(12, 0))

        bottom = ttk.Frame(self)
        bottom.pack(fill="x", pady=(14, 8))
        self.status = tk.StringVar(value=_("Başlamak için PDF ekleyin."))
        ttk.Label(bottom, textvariable=self.status, style="Muted.TLabel").pack(side="left")
        self.merge_btn = ttk.Button(bottom, text=_("Birleştir"), style="Big.Accent.TButton",
                                    command=self.start_merge)
        self.merge_btn.pack(side="right")
        self.progress = ttk.Progressbar(self, mode="determinate")
        self.progress.pack(fill="x")

    def _setup_events(self):
        self.drop.drop_target_register(DND_FILES)
        self.drop.dnd_bind("<<Drop>>", self._on_drop)
        self.drop.dnd_bind("<<DragEnter>>", lambda e: self.drop.set_drag(True))
        self.drop.dnd_bind("<<DragLeave>>", lambda e: self.drop.set_drag(False))
        self.tree.drop_target_register(DND_FILES)
        self.tree.dnd_bind("<<Drop>>", self._on_drop)

        self.tree.bind("<<TreeviewSelect>>", lambda e: self._sync_range_entry())
        self.tree.bind("<Delete>", lambda e: self.remove_selected())
        self.range_var.trace_add("write", lambda *a: self._on_range_edit())
        self._setup_drag()

    # ---------- ekleme ----------
    def _on_drop(self, event):
        self.drop.set_drag(False)
        self._add_paths(self.tk.splitlist(event.data))

    def add_files(self):
        paths = filedialog.askopenfilenames(
            title=_("PDF seç"), filetypes=[(_("PDF dosyaları"), "*.pdf"), (_("Tümü"), "*.*")]
        )
        self._add_paths(paths)

    def add_paths(self, paths):
        self._add_paths(paths)

    def _add_paths(self, paths):
        expanded: list[str] = []
        for p in paths:
            p = os.path.normpath(p)
            if os.path.isdir(p):
                expanded += sorted(
                    os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith(".pdf")
                )
            else:
                expanded.append(p)
        skipped = [Path(p).name for p in expanded if not p.lower().endswith(".pdf")]
        added = 0
        for p in expanded:
            if p.lower().endswith(".pdf") and self._try_add(p):
                added += 1
        if skipped:
            messagebox.showwarning(_("PDF değil"), _("Atlandı:") + "\n" + "\n".join(skipped))
        self._refresh()
        if added:
            self.tree.selection_set(str(len(self.items) - 1))

    def _try_add(self, path: str) -> bool:
        pw = self.passwords.get(path)
        while True:
            try:
                n = merger.page_count(path, pw)
                break
            except merger.PasswordRequired as pwe:
                pw = simpledialog.askstring(
                    _("Şifreli PDF"), password_prompt(pwe, Path(path).name), show="*", parent=self
                )
                if pw is None:
                    return False
            except merger.MergeError as e:
                messagebox.showerror(_("Hata"), str(e))
                return False
        if pw:
            self.passwords[path] = pw
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        self.items.append({"path": path, "total": n, "ranges": "", "size": size})
        return True

    # ---------- liste ----------
    def _refresh(self, keep: list[int] | None = None):
        self.tree.delete(*self.tree.get_children())
        for i, it in enumerate(self.items):
            self.tree.insert(
                "", "end", iid=str(i), tags=(row_tag(i),),
                values=(i + 1, Path(it["path"]).name, human_size(it["size"]),
                        it["total"], it["ranges"] or _("hepsi")),
            )
        if keep:
            self.tree.selection_set([str(i) for i in keep if i < len(self.items)])
        self._update_status()
        self._sync_range_entry()

    def _update_status(self):
        if not self.items:
            self.status.set(_("Başlamak için PDF ekleyin."))
            return
        pages = 0
        for it in self.items:
            try:
                pages += len(merger.parse_ranges(it["ranges"], it["total"]))
            except merger.MergeError:
                pass
        size = human_size(sum(it["size"] for it in self.items))
        self.status.set(_("{n} dosya  •  çıktıda {pages} sayfa  •  kaynak {size}").format(
            n=len(self.items), pages=pages, size=size))

    def _selected(self) -> list[int]:
        return sorted(int(i) for i in self.tree.selection())

    def remove_selected(self):
        for i in reversed(self._selected()):
            del self.items[i]
        self._refresh()

    def move(self, d: int):
        sel = self._selected()
        if not sel or (d < 0 and sel[0] == 0) or (d > 0 and sel[-1] == len(self.items) - 1):
            return
        for i in (sel if d < 0 else reversed(sel)):
            self.items[i], self.items[i + d] = self.items[i + d], self.items[i]
        self._refresh(keep=[i + d for i in sel])

    def clear(self):
        self.items.clear()
        self._refresh()

    # ---------- sayfa seçimi ----------
    def _sync_range_entry(self):
        sel = self._selected()
        self._syncing = True
        if sel:
            self.range_entry.configure(state="normal")
            vals = {self.items[i]["ranges"] for i in sel}
            self.range_var.set(vals.pop() if len(vals) == 1 else "")
        else:
            self.range_var.set("")
            self.range_entry.configure(state="disabled")
        self._syncing = False
        self._hint_ok()

    def _hint_ok(self, msg: str | None = None):
        if msg:
            self.range_hint.configure(text=msg, style="Error.TLabel")
        else:
            self.range_hint.configure(text=RANGE_HINT, style="Muted.TLabel")

    def _on_range_edit(self):
        if getattr(self, "_syncing", False):
            return
        sel = self._selected()
        text = self.range_var.get()
        err = None
        for i in sel:
            try:
                merger.parse_ranges(text, self.items[i]["total"])
            except merger.MergeError as e:
                err = str(e)
        self._hint_ok(err)
        if err:
            return
        for i in sel:
            self.items[i]["ranges"] = text.strip()
            self.tree.set(str(i), "pages", text.strip() or _("hepsi"))
        self._update_status()

    # ---------- birleştirme ----------
    def start_merge(self):
        if self.busy:
            return
        if not self.items:
            messagebox.showwarning(_("Eksik"), _("Önce PDF ekleyin."))
            return
        if len(self.items) < 2 and not self.items[0]["ranges"]:
            messagebox.showwarning(_("Eksik"), _("Birleştirmek için en az 2 PDF ekleyin."))
            return
        for it in self.items:
            try:
                merger.parse_ranges(it["ranges"], it["total"])
            except merger.MergeError as e:
                messagebox.showerror(_("Sayfa seçimi hatalı"), f"{Path(it['path']).name}: {e}")
                return
        out = filedialog.asksaveasfilename(
            title=_("Birleşik PDF'i kaydet"),
            defaultextension=".pdf",
            filetypes=[("PDF", "*.pdf")],
            initialdir=str(Path(self.items[0]["path"]).parent),
            initialfile=_("birlesik.pdf"),
        )
        if not out:
            return
        out = os.path.normpath(out)
        self.busy = True
        token = self.token = Token()
        self.merge_btn.configure(text=_("✕  İptal"), command=self.cancel)
        self.progress.configure(value=0, maximum=len(self.items))
        self.status.set(_("Birleştiriliyor…"))

        work_items = [(it["path"], it["ranges"]) for it in self.items]
        pws = dict(self.passwords)
        bm = self.bookmarks.get()

        def work():
            try:
                with bind(token):
                    n = merger.merge_pdfs(
                        work_items, out, pws, bm,
                        progress=lambda d, t: self.q.put(("p", d)),
                    )
                self.q.put(("ok", (out, n)))
            except Cancelled:
                self.q.put(("cancel", None))
            except Exception as e:
                self.q.put(("err", explain(e)))

        threading.Thread(target=work, daemon=True).start()
        self.after(80, self._poll)

    def cancel(self):
        """Birleştirmeyi durdurur; yarım dosya bırakmaz."""
        if self.busy and self.token:
            self.token.set()
            self.merge_btn.state(["disabled"])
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
                self.merge_btn.configure(text=_("Birleştir"), command=self.start_merge)
                self.merge_btn.state(["!disabled"])
                if kind == "cancel":
                    self.progress.configure(value=0)
                    self.status.set(_("İptal edildi: birleşik dosya oluşturulmadı."))
                elif kind == "ok":
                    out, n = val
                    self.progress.configure(value=self.progress["maximum"])
                    self.status.set(_("Tamam: {n} sayfa kaydedildi.").format(n=n))
                    if messagebox.askyesno(_("Bitti"), _("{n} sayfa birleştirildi.\n\n{out}\n\nKlasörde göstereyim mi?").format(n=n, out=out)):
                        subprocess.Popen(["explorer", "/select,", out])
                else:
                    self.status.set(_("Hata oluştu."))
                    messagebox.showerror(_("Hata"), val)
                return
        except queue.Empty:
            pass
        self.after(80, self._poll)
