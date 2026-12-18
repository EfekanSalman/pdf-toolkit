# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Karşılaştır, Form doldur, Yer imleri ve Klasör izle sekmeleri."""
from __future__ import annotations

import os
import queue
import subprocess
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from tkinterdnd2 import DND_FILES

import extra_tools as X
import merger
from cancel import Cancelled, Token, bind
from errors import explain, for_file, password_prompt
from i18n import _
from ui_common import DropZone, on_theme, pal, row_tag, style_tree


def open_pdf_dialog(parent, path: str):
    """Şifre sorarak PDF'i doğrular. (yol, şifre, sayfa_sayısı) ya da None."""
    path = os.path.normpath(path)
    pw = None
    while True:
        try:
            return path, pw, merger.page_count(path, pw)
        except merger.PasswordRequired as pwe:
            pw = simpledialog.askstring(_("Şifreli PDF"), password_prompt(pwe, Path(path).name),
                                      show="*", parent=parent)
            if pw is None:
                return None
        except merger.MergeError as e:
            messagebox.showerror(_("Hata"), str(e), parent=parent)
            return None


def make_drop(parent, text, on_paths, height=84, exts=(".pdf",)):
    def pick():
        p = filedialog.askopenfilename(title=_("Dosya seç"), filetypes=[("PDF", " ".join("*" + e for e in exts))])
        if p:
            on_paths([p])

    d = DropZone(parent, text, pick, height=height)
    d.drop_target_register(DND_FILES)
    d.dnd_bind("<<Drop>>", lambda e: (d.set_drag(False), on_paths(d.tk.splitlist(e.data))))
    d.dnd_bind("<<DragEnter>>", lambda e: d.set_drag(True))
    d.dnd_bind("<<DragLeave>>", lambda e: d.set_drag(False))
    return d, pick


def show_in_folder(path):
    subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])


class Worker:
    """İş parçacığında çalıştırıp sonucu arayüz iş parçacığına getirir."""

    def __init__(self, widget, on_say=None):
        self.w = widget
        self.on_say = on_say
        self.q: queue.Queue = queue.Queue()
        self.token = None

    def say(self, text: str):
        """İş parçacığından güvenle durum mesajı gönderir."""
        self.q.put(("say", text))

    def cancel(self):
        """Çalışan işi durdurur (iptal edilince done('cancel', None) çağrılır)."""
        if self.token:
            self.token.set()

    def run(self, fn, done):
        self.token = token = Token()

        def work():
            try:
                with bind(token):
                    self.q.put(("ok", fn()))
            except Cancelled:
                self.q.put(("cancel", None))
            except Exception as e:
                self.q.put(("err", e))

        threading.Thread(target=work, daemon=True).start()
        self.w.after(100, lambda: self._poll(done))

    def _poll(self, done):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "say":
                    if self.on_say:
                        self.on_say(val)
                    continue
                done(kind, val)
                return
        except queue.Empty:
            self.w.after(100, lambda: self._poll(done))


# ------------------------------------------------------------------ KARŞILAŞTIR
class CompareTab(ttk.Frame):
    KEY = "compare"

    def __init__(self, master):
        super().__init__(master, padding=(16, 14))
        self.files = {"old": None, "new": None}  # (yol, şifre, n)
        self.report = None
        self.status = tk.StringVar(value=_("İki PDF seçin; kelime kelime karşılaştırılır."))
        self.worker = Worker(self, self.status.set)
        top = ttk.Frame(self)
        top.pack(fill="x")
        self.drops, self.labels = {}, {}
        for col, (key, title) in enumerate((("old", _("ESKİ sürüm")), ("new", _("YENİ sürüm")))):
            box = ttk.Frame(top)
            box.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 8, 0))
            top.columnconfigure(col, weight=1)
            ttk.Label(box, text=title, style="Section.TLabel").pack(anchor="w")
            d, _pick = make_drop(box, _("{title} PDF'ini buraya sürükleyin\n(veya tıklayıp seçin)").format(title=title),
                             lambda p, k=key: self.set_file(k, p), height=96)
            d.pack(fill="x", pady=(4, 4))
            self.drops[key] = d
            self.labels[key] = ttk.Label(box, text=_("Seçilmedi"), style="Muted.TLabel")
            self.labels[key].pack(anchor="w")
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(12, 8))
        ttk.Label(bar, textvariable=self.status, style="Muted.TLabel").pack(side="left")
        self.open_btn = ttk.Button(bar, text=_("Raporu aç"), command=self.open_report, state="disabled")
        self.open_btn.pack(side="right")
        ttk.Button(bar, text=_("⇄ Yer değiştir"), command=self.swap).pack(side="right", padx=8)
        self.run_btn = ttk.Button(bar, text=_("Karşılaştır"), style="Big.Accent.TButton", command=self.start)
        self.run_btn.pack(side="right", padx=8)
        ttk.Label(self, text=_("Değişiklikler"), style="Section.TLabel").pack(anchor="w")
        wrap = ttk.Frame(self)
        wrap.pack(fill="both", expand=True, pady=(4, 0))
        self.list = tk.Text(wrap, wrap="word", height=12, relief="flat", font=("Segoe UI", 10), padx=10, pady=8)
        sb = ttk.Scrollbar(wrap, command=self.list.yview)
        self.list.configure(yscrollcommand=sb.set, state="disabled")
        self.list.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        on_theme(lambda: self.list.configure(bg=pal()["card"], fg=pal()["text"], insertbackground=pal()["text"]))
        ttk.Label(self, text=_("Rapor PDF'inde eski sayfa solda (silinenler kırmızı), yeni sayfa sağda "
                               "(eklenenler yeşil) yan yana gösterilir. Taranmış PDF'lerde önce OCR uygulayın."),
                  style="Muted.TLabel").pack(anchor="w", pady=(6, 0))

    def add_paths(self, paths):
        pdfs = [p for p in paths if p.lower().endswith(".pdf")]
        for p in pdfs[:2]:
            self.set_file("old" if not self.files["old"] else "new", [p])

    def set_file(self, key, paths):
        pdfs = [p for p in paths if p.lower().endswith(".pdf")]
        if not pdfs:
            return
        if len(pdfs) >= 2:  # iki dosya birden bırakıldı
            self.set_file("old", [pdfs[0]])
            self.set_file("new", [pdfs[1]])
            return
        res = open_pdf_dialog(self, pdfs[0])
        if res:
            self.files[key] = res
            self.labels[key].configure(text=_("{name}  •  {n} sayfa").format(name=Path(res[0]).name, n=res[2]))

    def swap(self):
        self.files["old"], self.files["new"] = self.files["new"], self.files["old"]
        for k in ("old", "new"):
            f = self.files[k]
            self.labels[k].configure(text=_("{name}  •  {n} sayfa").format(name=Path(f[0]).name, n=f[2]) if f else _("Seçilmedi"))

    def _set_list(self, lines):
        self.list.configure(state="normal")
        self.list.delete("1.0", "end")
        self.list.insert("end", "\n".join(lines))
        self.list.configure(state="disabled")

    def start(self):
        a, b = self.files["old"], self.files["new"]
        if not a or not b:
            messagebox.showwarning(_("Eksik"), _("Eski ve yeni PDF'i seçin."))
            return
        self.run_btn.configure(text=_("✕  İptal"), command=self._cancel)
        self.status.set(_("Karşılaştırılıyor…"))
        out_dir = str(Path(b[0]).parent)
        self.worker.run(lambda: X.compare_pdfs(a[0], b[0], out_dir, a[1], b[1], self.worker.say), self._done)

    def _cancel(self):
        self.worker.cancel()
        self.run_btn.state(["disabled"])
        self.status.set(_("İptal ediliyor… (geçerli adım bitince durur)"))

    def _done(self, kind, val):
        self.run_btn.configure(text=_("Karşılaştır"), command=self.start)
        self.run_btn.state(["!disabled"])
        if kind == "cancel":
            self.status.set(_("İptal edildi."))
            return
        if kind == "err":
            self.status.set(_("Hata"))
            messagebox.showerror(_("Karşılaştırılamadı"), str(val))
            return
        if not val.out:
            self.status.set(_("Fark yok: iki belgenin metni aynı."))
            self._set_list([_("Metin farkı bulunamadı. (Yalnızca resim/biçim farkları algılanmaz.)")])
            self.open_btn.state(["disabled"])
            return
        self.report = val.out
        self.open_btn.state(["!disabled"])
        self.status.set(_("{n} değişiklik  •  {deleted} kelime silindi, {inserted} eklendi").format(
            n=len(val.changes), deleted=val.deleted, inserted=val.inserted))
        lines = val.changes[:500] + ([_("… ve {n} değişiklik daha (rapora bakın)").format(n=len(val.changes) - 500)]
                                     if len(val.changes) > 500 else [])
        self._set_list(lines)

    def open_report(self):
        if self.report and os.path.exists(self.report):
            os.startfile(self.report)


# ------------------------------------------------------------------ FORM DOLDUR
class FormTab(ttk.Frame):
    KEY = "form"

    def __init__(self, master):
        super().__init__(master, padding=(16, 14))
        self.pdf = None  # (yol, şifre, n)
        self.vars: dict[str, tk.Variable] = {}
        self.flatten = tk.BooleanVar(value=False)
        self.worker = Worker(self)
        self.drop, self.open_dialog = make_drop(self, _("Doldurulabilir PDF formunu buraya sürükleyin\n(veya tıklayıp seçin)"),
                                                self.add_paths, height=84)
        self.drop.pack(fill="x")
        self.file_lbl = ttk.Label(self, text="", style="Muted.TLabel")
        self.file_lbl.pack(anchor="w", pady=(6, 6))

        wrap = ttk.Frame(self)
        wrap.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(wrap, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(wrap, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.inner = ttk.Frame(self.canvas, padding=(4, 4))
        self.win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win, width=e.width))
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))
        on_theme(lambda: self.canvas.configure(bg=pal()["bg"]))

        bot = ttk.Frame(self)
        bot.pack(fill="x", pady=(10, 0))
        ttk.Checkbutton(bot, text=_("Formu sabitle (artık düzenlenemez, her programda aynı görünür)"),
                        variable=self.flatten).pack(side="left")
        ttk.Button(bot, text=_("Alanları boşalt"), command=self.reset).pack(side="left", padx=14)
        self.save_btn = ttk.Button(bot, text=_("Kaydet"), style="Big.Accent.TButton", command=self.save)
        self.save_btn.pack(side="right")
        self.status = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.status, style="Muted.TLabel").pack(anchor="w", pady=(6, 0))
        self._empty(_("Bir PDF formu seçin. Doldurulabilir alanlar burada listelenir."))

    def _wheel(self, e):
        self.canvas.yview_scroll(int(-e.delta / 120), "units")

    def _empty(self, text):
        for w in self.inner.winfo_children():
            w.destroy()
        ttk.Label(self.inner, text=text, style="Muted.TLabel").pack(anchor="w", pady=20)

    def add_paths(self, paths):
        pdfs = [p for p in paths if p.lower().endswith(".pdf")]
        if not pdfs:
            return
        res = open_pdf_dialog(self, pdfs[0])
        if not res:
            return
        try:
            fields = X.read_form(res[0], res[1])
        except Exception as e:
            messagebox.showerror(_("Hata"), explain(e, Path(res[0]).name))
            return
        self.pdf = res
        self.file_lbl.configure(text=_("{name}  •  {n} sayfa  •  {fields} alan").format(
            name=Path(res[0]).name, n=res[2], fields=len(fields)))
        self._build_fields(fields)

    def _build_fields(self, fields):
        for w in self.inner.winfo_children():
            w.destroy()
        self.vars.clear()
        self.fields = fields
        if not fields:
            self._empty(_("Bu PDF'te doldurulabilir alan yok. (Düz bir PDF'e yazı eklemek için Damga ya da "
                          "İmza aracını kullanabilirsiniz.)"))
            return
        g = self.inner
        g.columnconfigure(1, weight=1)
        last_page = None
        r = 0
        for f in fields:
            if f["page"] != last_page:
                ttk.Label(g, text=_("Sayfa {n}").format(n=f["page"]), style="Section.TLabel").grid(
                    row=r, column=0, columnspan=2, sticky="w", pady=(10 if r else 0, 4))
                r += 1
                last_page = f["page"]
            label = f["label"] or f["name"]
            if len(label) > 48:
                label = label[:45] + "…"
            ttk.Label(g, text=label).grid(row=r, column=0, sticky="w", padx=(8, 16), pady=3)
            st = "disabled" if f["readonly"] else "normal"
            if f["type"] == "check":
                v = tk.BooleanVar(value=bool(f["value"]))
                ttk.Checkbutton(g, variable=v, state=st).grid(row=r, column=1, sticky="w")
            elif f["type"] == "radio":
                v = tk.StringVar(value=f["value"])
                fr = ttk.Frame(g)
                fr.grid(row=r, column=1, sticky="w")
                for ch in f["choices"]:
                    ttk.Radiobutton(fr, text=ch, value=ch, variable=v, state=st).pack(side="left", padx=(0, 12))
            elif f["type"] in ("combo", "list"):
                v = tk.StringVar(value=f["value"])
                ttk.Combobox(g, textvariable=v, values=f["choices"], width=40,
                             state="disabled" if f["readonly"] else "normal").grid(row=r, column=1, sticky="w")
            else:
                v = tk.StringVar(value=f["value"])
                ttk.Entry(g, textvariable=v, width=60, state=st).grid(row=r, column=1, sticky="we", padx=(0, 8))
            self.vars[f["name"]] = v
            r += 1
        self.canvas.yview_moveto(0)

    def reset(self):
        for v in self.vars.values():
            v.set(False if isinstance(v, tk.BooleanVar) else "")

    def save(self):
        if not self.pdf:
            messagebox.showwarning(_("Eksik"), _("Önce bir PDF formu seçin."))
            return
        if not self.vars:
            messagebox.showinfo(_("Alan yok"), _("Bu PDF'te doldurulabilir alan yok."))
            return
        values = {k: v.get() for k, v in self.vars.items()}
        path, pw, _n = self.pdf
        self.save_btn.state(["disabled"])
        self.status.set(_("Kaydediliyor…"))
        self.worker.run(lambda: X.fill_form(path, str(Path(path).parent), values, self.flatten.get(), pw),
                        self._done)

    def _done(self, kind, val):
        self.save_btn.state(["!disabled"])
        if kind == "err":
            self.status.set("")
            messagebox.showerror(_("Kaydedilemedi"), str(val))
            return
        self.status.set(_("Kaydedildi: {name}").format(name=Path(val).name))
        if messagebox.askyesno(_("Bitti"), _("Form kaydedildi.\n\n{path}\n\nKlasörde göstereyim mi?").format(path=val)):
            show_in_folder(val)


# ------------------------------------------------------------------ YER İMLERİ
class TocTab(ttk.Frame):
    KEY = "toc"

    def __init__(self, master):
        super().__init__(master, padding=(16, 14))
        self.pdf = None
        self.toc: list[list] = []  # [seviye, başlık, sayfa]
        self.title_v = tk.StringVar()
        self.page_v = tk.StringVar(value="1")
        self.worker = Worker(self)

        self.drop, self.open_dialog = make_drop(self, _("PDF'i buraya sürükleyin (veya tıklayıp seçin)"),
                                                self.add_paths, height=60)
        self.drop.pack(fill="x")
        self.file_lbl = ttk.Label(self, text="", style="Muted.TLabel")
        self.file_lbl.pack(anchor="w", pady=(6, 6))

        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(mid, columns=("page",), show="tree headings", selectmode="browse")
        self.tree.heading("#0", text=_("Başlık"), anchor="w")
        self.tree.heading("page", text=_("Sayfa no"), anchor="center")
        self.tree.column("#0", width=520, stretch=True)
        self.tree.column("page", width=80, anchor="center", stretch=False)
        sb = ttk.Scrollbar(mid, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        style_tree(self.tree)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._load_sel())
        self.tree.bind("<Delete>", lambda e: self.delete())

        side = ttk.Frame(mid)
        side.pack(side="left", fill="y", padx=(12, 0))
        for text, cmd in [(_("＋ Başlık ekle"), lambda: self.add(False)), (_("＋ Alt başlık"), lambda: self.add(True)),
                          (_("▲ Yukarı"), lambda: self.move(-1)), (_("▼ Aşağı"), lambda: self.move(1)),
                          (_("→ İçeri al"), lambda: self.indent(1)), (_("← Dışarı al"), lambda: self.indent(-1)),
                          (_("✕ Sil"), self.delete), (_("Tümünü sil"), self.clear_all)]:
            ttk.Button(side, text=text, command=cmd, width=15).pack(fill="x", pady=2)
        ttk.Separator(side).pack(fill="x", pady=8)
        ttk.Button(side, text=_("✨ Otomatik bul"), command=self.guess, width=15).pack(fill="x", pady=2)
        ttk.Label(side, text=_("Yazı boyutuna göre\nbaşlıkları bulur"), style="Muted.TLabel").pack(anchor="w")

        ed = ttk.Frame(self)
        ed.pack(fill="x", pady=(10, 0))
        ttk.Label(ed, text=_("Başlık"), style="Section.TLabel").pack(side="left")
        self.title_e = ttk.Entry(ed, textvariable=self.title_v, width=50)
        self.title_e.pack(side="left", padx=8, fill="x", expand=True)
        ttk.Label(ed, text=_("Sayfa no"), style="Section.TLabel").pack(side="left", padx=(10, 0))
        ttk.Spinbox(ed, textvariable=self.page_v, from_=1, to=99999, width=6).pack(side="left", padx=8)
        ttk.Button(ed, text=_("Değiştir"), command=self.apply_edit).pack(side="left")
        self.title_e.bind("<Return>", lambda e: self.apply_edit())

        bot = ttk.Frame(self)
        bot.pack(fill="x", pady=(10, 0))
        self.status = tk.StringVar(value=_("Yer imleri, PDF okuyucuda kenar çubuğunda içindekiler olarak görünür."))
        ttk.Label(bot, textvariable=self.status, style="Muted.TLabel").pack(side="left")
        self.save_btn = ttk.Button(bot, text=_("Kaydet"), style="Big.Accent.TButton", command=self.save)
        self.save_btn.pack(side="right")

    # ----- dosya -----
    def add_paths(self, paths):
        pdfs = [p for p in paths if p.lower().endswith(".pdf")]
        if not pdfs:
            return
        res = open_pdf_dialog(self, pdfs[0])
        if not res:
            return
        self.pdf = res
        self.toc = X.read_toc(res[0], res[1])[0]
        self.file_lbl.configure(text=_("{name}  •  {n} sayfa  •  {marks} yer imi").format(
            name=Path(res[0]).name, n=res[2], marks=len(self.toc)))
        self._refresh(0 if self.toc else None)

    # ----- liste işlemleri (düz liste + seviye) -----
    def _refresh(self, sel=None):
        self.tree.delete(*self.tree.get_children())
        parents = {0: ""}
        for i, (lvl, title, page) in enumerate(self.toc):
            parent = parents.get(lvl - 1, "")
            self.tree.insert(parent, "end", iid=str(i), text=title, values=(page,), open=True, tags=(row_tag(i),))
            parents[lvl] = str(i)
        if sel is not None and 0 <= sel < len(self.toc):
            self.tree.selection_set(str(sel))
            self.tree.see(str(sel))

    def _sel(self):
        s = self.tree.selection()
        return int(s[0]) if s else None

    def _end(self, i):
        """i'nin alt ağacının bittiği yer (dahil değil)."""
        j = i + 1
        while j < len(self.toc) and self.toc[j][0] > self.toc[i][0]:
            j += 1
        return j

    def _load_sel(self):
        i = self._sel()
        if i is not None:
            self.title_v.set(self.toc[i][1])
            self.page_v.set(str(self.toc[i][2]))

    def _page(self):
        try:
            p = int(self.page_v.get())
        except ValueError:
            p = 1
        return max(1, min(p, self.pdf[2] if self.pdf else p))

    def add(self, child):
        if not self.pdf:
            messagebox.showwarning(_("Eksik"), _("Önce bir PDF seçin."))
            return
        i = self._sel()
        title = simpledialog.askstring(_("Yeni yer imi"), _("Başlık:"), parent=self)
        if not title:
            return
        page = self._page()
        if i is None:
            self.toc.append([1, title, page])
            k = len(self.toc) - 1
        elif child:
            k = i + 1
            self.toc.insert(k, [self.toc[i][0] + 1, title, page])
        else:
            k = self._end(i)
            self.toc.insert(k, [self.toc[i][0], title, page])
        self._refresh(k)

    def apply_edit(self):
        i = self._sel()
        if i is None:
            return
        self.toc[i][1] = self.title_v.get().strip() or self.toc[i][1]
        self.toc[i][2] = self._page()
        self._refresh(i)

    def delete(self):
        i = self._sel()
        if i is None:
            return
        del self.toc[i:self._end(i)]
        self._refresh(min(i, len(self.toc) - 1))

    def clear_all(self):
        if self.toc and messagebox.askyesno(_("Tümünü sil"), _("Tüm yer imleri silinsin mi? (Kaydedene kadar dosya değişmez.)")):
            self.toc.clear()
            self._refresh()

    def move(self, d):
        i = self._sel()
        if i is None:
            return
        lvl, end = self.toc[i][0], self._end(i)
        block = self.toc[i:end]
        if d < 0:
            k = i - 1  # önceki kardeşin başı
            while k >= 0 and self.toc[k][0] > lvl:
                k -= 1
            if k < 0 or self.toc[k][0] < lvl:
                return
            self.toc[k:end] = block + self.toc[k:i]
            self._refresh(k)
        else:
            if end >= len(self.toc) or self.toc[end][0] < lvl:
                return
            nxt_end = self._end(end)
            nxt = self.toc[end:nxt_end]
            self.toc[i:nxt_end] = nxt + block
            self._refresh(i + len(nxt))

    def indent(self, d):
        i = self._sel()
        if i is None:
            return
        lvl, end = self.toc[i][0], self._end(i)
        if d > 0 and (i == 0 or self.toc[i - 1][0] < lvl):
            return  # üstünde aynı seviyede başlık yoksa içeri alınamaz
        if d < 0 and lvl == 1:
            return
        for t in self.toc[i:end]:
            t[0] += d
        self._refresh(i)

    def guess(self):
        if not self.pdf:
            messagebox.showwarning(_("Eksik"), _("Önce bir PDF seçin."))
            return
        if self.toc and not messagebox.askyesno(_("Otomatik bul"), _("Mevcut liste, bulunan başlıklarla değiştirilsin mi?")):
            return
        self.status.set(_("Başlıklar aranıyor…"))
        path, pw, _n = self.pdf
        self.worker.run(lambda: X.guess_toc(path, pw), self._guessed)

    def _guessed(self, kind, val):
        if kind == "err":
            self.status.set("")
            messagebox.showerror(_("Bulunamadı"), str(val))
            return
        self.toc = val
        self._refresh(0)
        self.status.set(_("{n} başlık bulundu. Kontrol edip gerekirse düzenleyin, sonra Kaydet.").format(n=len(val)))

    def save(self):
        if not self.pdf:
            messagebox.showwarning(_("Eksik"), _("Önce bir PDF seçin."))
            return
        path, pw, _n = self.pdf
        toc = [list(t) for t in self.toc]
        self.save_btn.state(["disabled"])
        self.worker.run(lambda: X.write_toc(path, str(Path(path).parent), toc, pw), self._saved)

    def _saved(self, kind, val):
        self.save_btn.state(["!disabled"])
        if kind == "err":
            messagebox.showerror(_("Kaydedilemedi"), str(val))
            return
        self.status.set(_("Kaydedildi: {name}").format(name=Path(val).name))
        if messagebox.askyesno(_("Bitti"), _("Yer imleri kaydedildi.\n\n{path}\n\nKlasörde göstereyim mi?").format(path=val)):
            show_in_folder(val)


# ------------------------------------------------------------------ KLASÖR İZLE
def _watch_actions():
    import converter
    import imagetools
    import pdftools

    img = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".bmp", ".tif", ".tiff")

    def clean(p, out):
        if p.lower().endswith(".pdf"):
            return [X.clean_pdf(p, out)]
        return [X.strip_image_meta(p, out)[0]]

    def ocr(p, out):
        langs = pdftools.ocr_languages()
        lang = "tur+eng" if {"tur", "eng"} <= set(langs) else (langs[0] if langs else "eng")
        return [pdftools.ocr_pdf(p, out, lang)]

    def compress(p, out):
        r = pdftools.compress_pdf(p, out, "medium")
        return [r.out] if r.out else []

    def image(p, out):
        r = imagetools.compress_image(p, out, "webp", 82)
        return [r.out] if r.out else []

    office = converter.WORD_EXTS + converter.EXCEL_EXTS + converter.PPT_EXTS
    return {
        _("PDF'leri sıkıştır (orta)"): ((".pdf",), compress),
        _("Taranmış PDF'leri OCR'la (aranabilir PDF)"): ((".pdf",), ocr),
        _("Resimleri küçült (WebP)"): (img, image),
        _("Gizli bilgileri temizle (PDF + fotoğraf)"): ((".pdf",) + img[:4], clean),
        _("Word / Excel / PowerPoint → PDF"): (office, lambda p, out: [converter.office_to_pdf(p, out)]),
        _("Resimleri PDF'e çevir (her biri ayrı)"): (
            img, lambda p, out: [converter.images_to_pdf([p], os.path.join(out, Path(p).stem + ".pdf"))]),
    }


class WatchTab(ttk.Frame):
    KEY = "watch"
    NO_SAVE = ("status",)

    def __init__(self, master):
        super().__init__(master, padding=(16, 14))
        self.actions = _watch_actions()
        self.folder = tk.StringVar()
        self.out = tk.StringVar()
        self.action = tk.StringVar(value=next(iter(self.actions)))
        self.existing = tk.BooleanVar(value=False)
        self.autostart = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value=_("Durdu"))
        self.stop_ev: threading.Event | None = None
        self.q: queue.Queue = queue.Queue()

        ttk.Label(self, text=_("Bir klasöre bıraktığınız dosyalar, uygulama açık olduğu sürece kendiliğinden işlenir."),
                  style="Muted.TLabel").pack(anchor="w")
        g = ttk.Frame(self)
        g.pack(fill="x", pady=(10, 0))
        g.columnconfigure(1, weight=1)
        rows = [(_("İzlenecek klasör"), self.folder, _("Klasörü seç…")),
                (_("Çıktı klasörü"), self.out, _("Seç…"))]
        for r, (lbl, var, btn) in enumerate(rows):
            ttk.Label(g, text=lbl, style="Section.TLabel").grid(row=r, column=0, sticky="w", pady=4)
            ttk.Entry(g, textvariable=var).grid(row=r, column=1, sticky="we", padx=10, pady=4)
            ttk.Button(g, text=btn, command=lambda v=var: self._pick(v)).grid(row=r, column=2, pady=4)
        ttk.Label(g, text=_("Boş bırakırsanız '{folder}' alt klasörüne kaydedilir.").format(folder=_("islenenler")), style="Muted.TLabel").grid(
            row=2, column=1, sticky="w", padx=10)
        ttk.Label(g, text=_("Yapılacak iş"), style="Section.TLabel").grid(row=3, column=0, sticky="w", pady=(10, 4))
        ttk.Combobox(g, textvariable=self.action, values=list(self.actions), state="readonly", width=44).grid(
            row=3, column=1, sticky="w", padx=10, pady=(10, 4))
        r = ttk.Frame(self)
        r.pack(fill="x", pady=(8, 0))
        ttk.Checkbutton(r, text=_("Klasörde zaten olan dosyaları da işle"), variable=self.existing).pack(side="left")
        ttk.Checkbutton(r, text=_("Uygulama açılınca izlemeyi kendiliğinden başlat"), variable=self.autostart).pack(
            side="left", padx=(24, 0))

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(14, 8))
        self.dot = tk.Canvas(bar, width=14, height=14, highlightthickness=0, bd=0)
        self.dot.pack(side="left")
        ttk.Label(bar, textvariable=self.status, style="Section.TLabel").pack(side="left", padx=6)
        self.btn = ttk.Button(bar, text=_("İzlemeyi başlat"), style="Big.Accent.TButton", command=self.toggle)
        self.btn.pack(side="right")
        ttk.Button(bar, text=_("Çıktı klasörünü aç"), command=self.open_out).pack(side="right", padx=8)

        ttk.Label(self, text=_("Kayıt"), style="Section.TLabel").pack(anchor="w")
        wrap = ttk.Frame(self)
        wrap.pack(fill="both", expand=True, pady=(4, 0))
        self.log = tk.Text(wrap, height=10, relief="flat", font=("Consolas", 10), padx=10, pady=8, state="disabled")
        sb = ttk.Scrollbar(wrap, command=self.log.yview)
        self.log.configure(yscrollcommand=sb.set)
        self.log.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        on_theme(self._theme)

    def _theme(self):
        self.log.configure(bg=pal()["card"], fg=pal()["text"])
        self._dot()

    def _dot(self):
        self.dot.delete("all")
        self.dot.configure(bg=pal()["bg"])
        self.dot.create_oval(2, 2, 12, 12, fill="#16a34a" if self.stop_ev else "#9ca3af", outline="")

    def _pick(self, var):
        d = filedialog.askdirectory(title=_("Klasör seç"))
        if d:
            var.set(os.path.normpath(d))

    def add_paths(self, paths):
        dirs = [p for p in paths if os.path.isdir(p)]
        if dirs:
            self.folder.set(os.path.normpath(dirs[0]))

    def after_restore(self):
        if self.action.get() not in self.actions:
            self.action.set(next(iter(self.actions)))
        if self.autostart.get() and os.path.isdir(self.folder.get()):
            self.after(500, self.start)

    def _out_dir(self):
        return self.out.get().strip() or os.path.join(self.folder.get().strip(), _("islenenler"))

    def open_out(self):
        d = self._out_dir()
        if os.path.isdir(d):
            os.startfile(d)

    def write(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", f"{datetime.now():%H:%M:%S}  {text}\n")
        lines = int(self.log.index("end-1c").split(".")[0])
        if lines > 1000:
            self.log.delete("1.0", f"{lines - 1000}.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def toggle(self):
        if self.stop_ev:
            self.stop()
        else:
            self.start()

    def start(self):
        folder = self.folder.get().strip()
        if not os.path.isdir(folder):
            messagebox.showwarning(_("Klasör yok"), _("İzlenecek klasörü seçin."))
            return
        out = self._out_dir()
        try:
            os.makedirs(out, exist_ok=True)
        except OSError as e:
            messagebox.showerror(_("Hata"), _("Çıktı klasörü oluşturulamadı: {error}").format(error=e))
            return
        exts, fn = self.actions[self.action.get()]
        self.stop_ev = threading.Event()
        self.btn.configure(text=_("Durdur"))
        self.status.set(_("İzleniyor: {folder}").format(folder=folder))
        self._dot()
        self.write(_("Başladı — {action}").format(action=self.action.get()))
        threading.Thread(target=self._loop, args=(folder, out, exts, fn, self.existing.get(), self.stop_ev),
                         daemon=True).start()
        self.after(300, self._poll)

    def stop(self):
        if self.stop_ev:
            self.stop_ev.set()
        self.stop_ev = None
        self.btn.configure(text=_("İzlemeyi başlat"))
        self.status.set(_("Durdu"))
        self._dot()
        self.write(_("Durduruldu"))

    def _poll(self):
        try:
            while True:
                self.write(self.q.get_nowait())
        except queue.Empty:
            pass
        except tk.TclError:
            return
        if self.stop_ev or not self.q.empty():
            self.after(500, self._poll)

    def _loop(self, folder, out, exts, fn, existing, stop):
        def scan():
            res = {}
            try:
                for e in os.scandir(folder):
                    if e.is_file() and e.name.lower().endswith(exts) and not e.name.startswith(("~$", ".")):
                        st = e.stat()
                        res[e.path] = (st.st_size, st.st_mtime)
            except OSError as ex:
                self.q.put(_("Klasör okunamadı: {error}").format(error=ex))
            return res

        done = set() if existing else {(p, s) for p, s in scan().items()}
        last: dict = {}
        while not stop.is_set():
            now = scan()
            for p, sig in now.items():
                if (p, sig) in done:
                    continue
                if last.get(p) != sig or sig[0] == 0:  # hâlâ yazılıyor olabilir; bir tur bekle
                    continue
                done.add((p, sig))
                name = Path(p).name
                try:
                    outs = fn(p, out)
                    self.q.put(f"✓ {name} → {', '.join(Path(o).name for o in outs) if outs else _('değişiklik gerekmedi')}")
                except Exception as e:
                    self.q.put("✗ " + for_file(e, name))
            last = now
            stop.wait(2.0)
