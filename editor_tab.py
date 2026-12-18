# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sayfa düzenleyici: küçük resimlerle sayfa seç, sürükleyerek sırala, döndür, sil, çoğalt."""
from __future__ import annotations

import copy
import math
import os
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import pymupdf
from PIL import Image, ImageTk
from pypdf import PdfWriter
from tkinterdnd2 import DND_FILES

import converter
import merger
from errors import explain, password_prompt
import parallel
from i18n import _
from ui_common import DropZone, on_theme, pal

THUMB_W, THUMB_H = 128, 176
CELL_W, CELL_H = 160, 232
PAD = 8


class PageEditorTab(ttk.Frame):
    KEY = "editor"

    def __init__(self, master):
        super().__init__(master, padding=(16, 14))
        self.sources: list[dict] = []   # {path, reader, doc, pw}
        self.pages: list[dict] = []     # {src, idx, rot}
        self.sel: set[int] = set()
        self.last: int | None = None
        self.history: list[list[dict]] = []
        self.base: dict = {}            # (src, idx) -> PIL.Image (yüklenmiş küçük resim)
        self.photos: dict = {}          # (src, idx, rot) -> PhotoImage
        self.todo: list[tuple[int, int]] = []
        self._gen = 0                    # her _reset'te artar; eski işlerin sonuçları atılır
        self._jobs: list = []            # çalışan küçük resim işleri: (nesil, kaynak, gelecek, sayfalar)
        self.cols = 1
        self.drag = None
        self.ghost = None
        self.dirty = False
        self._build()
        on_theme(self.redraw)

    # ---------- arayüz ----------
    def _build(self):
        self.drop = DropZone(self, _("PDF'i buraya sürükleyin (veya tıklayıp seçin)"), self.open_dialog, height=64)
        self.drop.pack(fill="x", pady=(0, 8))
        self.drop.drop_target_register(DND_FILES)
        self.drop.dnd_bind("<<Drop>>", self._on_drop)
        self.drop.dnd_bind("<<DragEnter>>", lambda e: self.drop.set_drag(True))
        self.drop.dnd_bind("<<DragLeave>>", lambda e: self.drop.set_drag(False))

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 8))
        for text, cmd in [(_("⟲ Sola döndür"), lambda: self.rotate(-90)), (_("⟳ Sağa döndür"), lambda: self.rotate(90)),
                          (_("⧉ Çoğalt"), self.duplicate), (_("✕ Sil"), self.delete),
                          (_("◀ Sola taşı"), lambda: self.shift(-1)), (_("Sağa taşı ▶"), lambda: self.shift(1)),
                          (_("↶ Geri al"), self.undo)]:
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text=_("＋ PDF'ten sayfa ekle"), command=self.append_dialog).pack(side="right")

        wrap = ttk.Frame(self)
        wrap.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(wrap, highlightthickness=0, bd=0, takefocus=True)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.canvas.drop_target_register(DND_FILES)
        self.canvas.dnd_bind("<<Drop>>", self._on_drop)

        bottom = ttk.Frame(self)
        bottom.pack(fill="x", pady=(10, 4))
        self.status = tk.StringVar(value=_("Bir PDF açın. Sayfalara tıklayarak seçin, sürükleyerek sıralayın."))
        ttk.Label(bottom, textvariable=self.status, style="Muted.TLabel").pack(side="left")
        self.save_btn = ttk.Button(bottom, text=_("Kaydet"), style="Big.Accent.TButton", command=self.save)
        self.save_btn.pack(side="right")

        c = self.canvas
        c.bind("<Configure>", lambda e: self.redraw())
        c.bind("<ButtonPress-1>", self._press)
        c.bind("<B1-Motion>", self._motion)
        c.bind("<ButtonRelease-1>", self._release)
        c.bind("<MouseWheel>", lambda e: c.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        c.bind("<Delete>", lambda e: self.delete())
        c.bind("<Control-a>", lambda e: self.select_all())
        c.bind("<Control-z>", lambda e: self.undo())

    # ---------- açma ----------
    def _on_drop(self, event):
        self.drop.set_drag(False)
        self.add_paths(self.tk.splitlist(event.data))

    def open_dialog(self):
        p = filedialog.askopenfilename(title=_("PDF aç"), filetypes=[("PDF", "*.pdf")])
        if p:
            self.add_paths([p], replace=True)

    def append_dialog(self):
        if not self.sources:
            return self.open_dialog()
        ps = filedialog.askopenfilenames(title=_("Eklenecek PDF'ler"), filetypes=[("PDF", "*.pdf")])
        if ps:
            self.add_paths(ps, replace=False)

    def add_paths(self, paths, replace: bool | None = None):
        """İlk PDF açılır (var olan düzenleme onayla değiştirilir); diğerleri sona eklenir."""
        paths = [os.path.normpath(p) for p in paths if p.lower().endswith(".pdf")]
        if not paths:
            return
        if replace is None:
            replace = True
        if replace and self.sources and self.dirty:
            if not messagebox.askyesno(_("Kaydedilmemiş değişiklik"),
                                       _("Açık PDF'teki değişiklikler kaydedilmedi. Yine de yeni PDF açılsın mı?")):
                return
        if replace:
            self._reset()
        for p in paths:
            self._load(p)
        self.dirty = self.dirty if not replace else False
        self.redraw()
        self._pump()
        self._update_status()

    def _reset(self):
        for s in self.sources:
            try:
                s["doc"].close()
            except Exception:
                pass
        self.sources, self.pages, self.history = [], [], []
        self.sel.clear()
        self.base.clear()
        self.photos.clear()
        self.todo.clear()
        self._gen += 1
        self._jobs.clear()
        self.last = None
        self.dirty = False

    def _load(self, path: str):
        pw = None
        while True:
            try:
                reader = merger.open_pdf(path, pw)
                doc = converter._open_fitz(path, pw)
                break
            except merger.PasswordRequired as pwe:
                pw = simpledialog.askstring(_("Şifreli PDF"), password_prompt(pwe, Path(path).name),
                                            show="*", parent=self)
                if pw is None:
                    return
            except (merger.MergeError, converter.ConvertError) as e:
                messagebox.showerror(_("Hata"), str(e))
                return
        si = len(self.sources)
        self.sources.append({"path": path, "reader": reader, "doc": doc, "pw": pw})
        for i in range(len(reader.pages)):
            self.pages.append({"src": si, "idx": i, "rot": 0})
            self.todo.append((si, i))
        if si:
            self.dirty = True

    # ---------- küçük resimler (tembel) ----------
    def _pump(self):
        """Eksik küçük resimleri üretir: çok sayfalıysa arka plandaki süreçlerde (arayüz donmaz),
        azsa hemen."""
        by_src: dict = {}
        for si, idx in self.todo:
            if si < len(self.sources) and (si, idx) not in self.base:
                by_src.setdefault(si, []).append(idx)
        self.todo.clear()
        for si, idxs in by_src.items():
            src = self.sources[si]
            if parallel.usable(len(idxs)):
                try:
                    for part in parallel.chunks(idxs):
                        fut = parallel.pool().submit(parallel.thumb_pages,
                                                     (src["path"], src["pw"], part, THUMB_W, THUMB_H))
                        self._jobs.append((self._gen, si, fut, part))
                    continue
                except Exception:
                    parallel.reset()
            for idx in idxs:
                self._render_here(si, idx)
        if by_src:
            self.redraw()
        if self._jobs:
            self.after(50, self._collect)

    def _render_here(self, si: int, idx: int):
        try:
            pg = self.sources[si]["doc"][idx]
            z = min(THUMB_W / pg.rect.width, THUMB_H / pg.rect.height)
            pix = pg.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False)
            self.base[(si, idx)] = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        except Exception:
            self.base[(si, idx)] = Image.new("RGB", (THUMB_W, THUMB_H), "#cccccc")

    def _collect(self):
        """Biten arka plan işlerini alır; hepsini tek seferde çizer."""
        if not self.winfo_exists():
            return
        got, rest = False, []
        for gen, si, fut, part in self._jobs:
            if gen != self._gen:
                continue                       # PDF kapatılmış/değişmiş: sonucu at
            if not fut.done():
                rest.append((gen, si, fut, part))
                continue
            try:
                for idx, w, h, data in fut.result():
                    if data is None:
                        self.base[(si, idx)] = Image.new("RGB", (THUMB_W, THUMB_H), "#cccccc")
                    else:
                        self.base[(si, idx)] = Image.frombytes("RGB", (w, h), data)
            except Exception:                  # süreç havuzu bozuldu: bu parçayı burada üret
                parallel.reset()
                for idx in part:
                    if si < len(self.sources):
                        self._render_here(si, idx)
            got = True
        self._jobs = rest
        if got:
            self.redraw()
        if rest:
            self.after(50, self._collect)

    def _photo(self, pg):
        key = (pg["src"], pg["idx"], pg["rot"])
        if key not in self.photos:
            base = self.base.get((pg["src"], pg["idx"]))
            if base is None:
                return None
            img = base.rotate(-pg["rot"], expand=True) if pg["rot"] else base
            img.thumbnail((THUMB_W, THUMB_H))
            self.photos[key] = ImageTk.PhotoImage(img)
        return self.photos[key]

    # ---------- çizim ----------
    def redraw(self):
        try:
            c = self.canvas
            c.delete("all")
            p = pal()
            c.configure(bg=p["bg"])
            W = max(c.winfo_width(), CELL_W)
            self.cols = max(1, W // CELL_W)
            for i, pg in enumerate(self.pages):
                x0, y0 = (i % self.cols) * CELL_W + PAD, (i // self.cols) * CELL_H + PAD
                on = i in self.sel
                c.create_rectangle(x0, y0, x0 + CELL_W - PAD, y0 + CELL_H - PAD,
                                   fill=p["drop_hover"] if on else p["card"],
                                   outline=p["accent"] if on else p["drop_border"], width=3 if on else 1)
                cx = x0 + (CELL_W - PAD) / 2
                ph = self._photo(pg)
                if ph:
                    c.create_image(cx, y0 + 10 + THUMB_H / 2, image=ph)
                else:
                    c.create_text(cx, y0 + 10 + THUMB_H / 2, text="…", fill=p["muted"])
                label = str(i + 1)
                if len(self.sources) > 1:
                    label += f"  ({Path(self.sources[pg['src']]['path']).stem[:10]})"
                c.create_text(cx, y0 + CELL_H - PAD - 16, text=label, fill=p["text"], font=("Segoe UI", 9))
                if pg["rot"]:
                    c.create_text(x0 + 8, y0 + 12, text=f"↻{pg['rot']}°", fill=p["accent"],
                                  anchor="w", font=("Segoe UI", 8, "bold"))
            rows = max(1, math.ceil(len(self.pages) / self.cols))
            c.configure(scrollregion=(0, 0, W, rows * CELL_H + PAD))
            if self.drag and self.drag.get("active") and self.drag.get("slot") is not None:
                self._draw_slot(self.drag["slot"])
        except tk.TclError:
            pass

    def _slot_xy(self, slot):
        row, col = divmod(slot, self.cols)
        if slot == len(self.pages) and slot % self.cols == 0 and slot > 0:
            row, col = (slot - 1) // self.cols, self.cols
        return col * CELL_W + PAD - 4, row * CELL_H + PAD

    def _draw_slot(self, slot):
        self.canvas.delete("slot")
        x, y = self._slot_xy(slot)
        self.canvas.create_rectangle(x - 2, y, x + 2, y + CELL_H - PAD, fill=pal()["accent"],
                                     outline="", tags="slot")

    def _update_status(self):
        if not self.pages:
            self.status.set(_("Bir PDF açın. Sayfalara tıklayarak seçin, sürükleyerek sıralayın."))
        else:
            self.status.set(_("{n} sayfa  •  {sel} seçili").format(n=len(self.pages), sel=len(self.sel))
                            + (_("  •  kaydedilmedi") if self.dirty else ""))

    # ---------- seçim / sürükleme ----------
    def _hit(self, x, y):
        cx, cy = self.canvas.canvasx(x), self.canvas.canvasy(y)
        col, row = int(cx // CELL_W), int(cy // CELL_H)
        i = row * self.cols + col
        return i if 0 <= col < self.cols and 0 <= i < len(self.pages) else None

    def _press(self, e):
        self.canvas.focus_set()
        i = self._hit(e.x, e.y)
        self.drag = None
        if i is None:
            if not (e.state & 0x4):
                self.sel.clear()
            self.redraw()
            self._update_status()
            return
        if e.state & 0x4:  # Ctrl
            self.sel ^= {i}
        elif e.state & 0x1 and self.last is not None:  # Shift
            a, b = sorted((self.last, i))
            self.sel = set(range(a, b + 1))
        elif i not in self.sel:
            self.sel = {i}
        else:
            self.drag = {"i": i, "y0": e.y, "x0": e.x, "active": False, "slot": None, "collapse": True}
        if self.drag is None:
            self.drag = {"i": i, "y0": e.y, "x0": e.x, "active": False, "slot": None, "collapse": False}
        self.last = i
        self.redraw()
        self._update_status()

    def _slot_at(self, x, y):
        cx, cy = self.canvas.canvasx(x), self.canvas.canvasy(y)
        n = len(self.pages)
        row = max(0, int(cy // CELL_H))
        col = int(cx // CELL_W)
        if col >= self.cols:
            col, right = self.cols - 1, True
        else:
            right = (cx % CELL_W) > CELL_W / 2
        slot = row * self.cols + max(col, 0) + (1 if right else 0)
        return max(0, min(slot, n))

    def _motion(self, e):
        d = self.drag
        if not d:
            return
        if not d["active"]:
            if abs(e.x - d["x0"]) + abs(e.y - d["y0"]) < 8:
                return
            d["active"] = True
            self.canvas.configure(cursor="fleur")
            g = tk.Toplevel(self)
            g.overrideredirect(True)
            g.attributes("-topmost", True)
            txt = _("Sayfa {n}").format(n=d["i"] + 1) if len(self.sel) <= 1 else _("{n} sayfa").format(n=len(self.sel))
            tk.Label(g, text=f"📄 {txt}", bg=pal()["accent"], fg=pal()["ghost_fg"],
                     font=("Segoe UI Semibold", 10), padx=12, pady=6).pack()
            self.ghost = g
        if self.ghost:
            self.ghost.geometry(f"+{e.x_root + 14}+{e.y_root + 10}")
        h = self.canvas.winfo_height()
        if e.y < 30:
            self.canvas.yview_scroll(-1, "units")
        elif e.y > h - 30:
            self.canvas.yview_scroll(1, "units")
        d["slot"] = self._slot_at(e.x, e.y)
        self._draw_slot(d["slot"])

    def _release(self, e):
        d, self.drag = self.drag, None
        self.canvas.configure(cursor="")
        self.canvas.delete("slot")
        if self.ghost:
            self.ghost.destroy()
            self.ghost = None
        if not d:
            return
        if not d["active"]:
            if d.get("collapse"):
                self.sel = {d["i"]}
                self.redraw()
                self._update_status()
            return
        sel = sorted(self.sel)
        slot = d["slot"]
        if not sel or slot is None:
            return
        self._push()
        chosen = set(sel)
        moving = [self.pages[i] for i in sel]
        rest = [p for i, p in enumerate(self.pages) if i not in chosen]
        pos = slot - sum(1 for i in sel if i < slot)
        self.pages = rest[:pos] + moving + rest[pos:]
        self.sel = set(range(pos, pos + len(moving)))
        self.dirty = True
        self.redraw()
        self._update_status()

    # ---------- işlemler ----------
    def _push(self):
        self.history.append(copy.deepcopy(self.pages))
        del self.history[:-50]

    def undo(self):
        if not self.history:
            return
        self.pages = self.history.pop()
        self.sel = {i for i in self.sel if i < len(self.pages)}
        self.dirty = True
        self.redraw()
        self._update_status()

    def _need_sel(self) -> list[int]:
        s = sorted(self.sel)
        if not s:
            self.status.set(_("Önce sayfa seçin (tıklayın; Ctrl/Shift ile çoklu)."))
        return s

    def rotate(self, deg):
        s = self._need_sel()
        if not s:
            return
        self._push()
        for i in s:
            self.pages[i]["rot"] = (self.pages[i]["rot"] + deg) % 360
        self.dirty = True
        self.redraw()
        self._update_status()

    def delete(self):
        s = self._need_sel()
        if not s:
            return
        self._push()
        self.pages = [p for i, p in enumerate(self.pages) if i not in set(s)]
        self.sel.clear()
        self.dirty = True
        self.redraw()
        self._update_status()

    def duplicate(self):
        s = self._need_sel()
        if not s:
            return
        self._push()
        for i in reversed(s):
            self.pages.insert(i + 1, dict(self.pages[i]))
        self.sel = set()
        self.dirty = True
        self.redraw()
        self._update_status()

    def shift(self, d):
        s = self._need_sel()
        if not s or (d < 0 and s[0] == 0) or (d > 0 and s[-1] == len(self.pages) - 1):
            return
        self._push()
        for i in (s if d < 0 else reversed(s)):
            self.pages[i], self.pages[i + d] = self.pages[i + d], self.pages[i]
        self.sel = {i + d for i in s}
        self.dirty = True
        self.redraw()
        self._update_status()

    def select_all(self):
        self.sel = set(range(len(self.pages)))
        self.redraw()
        self._update_status()

    # ---------- kaydet ----------
    def save(self):
        if not self.pages:
            messagebox.showwarning(_("Eksik"), _("Kaydedilecek sayfa yok."))
            return
        first = Path(self.sources[self.pages[0]["src"]]["path"])
        out = filedialog.asksaveasfilename(
            title=_("Düzenlenmiş PDF'i kaydet"), defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
            initialdir=str(first.parent), initialfile=first.stem + _("_duzenlendi") + ".pdf")
        if not out:
            return
        out = os.path.normpath(out)
        if any(os.path.normcase(os.path.abspath(s["path"])) == os.path.normcase(os.path.abspath(out))
               for s in self.sources):
            messagebox.showerror(_("Hata"), _("Açık olan PDF'in üstüne yazılamaz. Farklı bir ad seçin."))
            return
        self.configure(cursor="watch")
        self.update_idletasks()
        fd, tmp = tempfile.mkstemp(suffix=".pdf.tmp", dir=os.path.dirname(out) or ".")
        os.close(fd)
        try:
            w = PdfWriter()
            for pg in self.pages:
                new = w.add_page(self.sources[pg["src"]]["reader"].pages[pg["idx"]])
                if pg["rot"]:
                    new.rotate(pg["rot"])
            with open(tmp, "wb") as f:
                w.write(f)
            w.close()
            check = merger.PdfReader(tmp)
            if len(check.pages) != len(self.pages):
                raise RuntimeError(_("Doğrulama başarısız: sayfa sayısı tutmuyor."))
            os.replace(tmp, out)
        except Exception as e:
            messagebox.showerror(_("Hata"), explain(e))
            return
        finally:
            self.configure(cursor="")
            if os.path.exists(tmp):
                os.remove(tmp)
        self.dirty = False
        self._update_status()
        if messagebox.askyesno(_("Bitti"), _("{n} sayfa kaydedildi.\n\n{path}\n\nKlasörde göstereyim mi?").format(
                n=len(self.pages), path=out)):
            import subprocess
            subprocess.Popen(["explorer", "/select,", out])
