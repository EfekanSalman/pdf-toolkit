# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ortak tema (Windows 11 görünümü, açık/koyu), bırakma alanı ve sürükleyerek sıralama."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk

import sv_ttk

from i18n import _

PALETTES = {
    "light": dict(bg="#fafafa", card="#ffffff", text="#1b1b1b", muted="#6b7280",
                  accent="#2563eb", drop="#f0f5ff", drop_hover="#dbe8ff",
                  drop_border="#9db9f2", zebra="#f6f8fc", ghost_fg="#ffffff",
                  side="#f0f2f6", side_hover="#e3e8f0", side_sel="#dbe8ff"),
    "dark": dict(bg="#1c1c1c", card="#2b2b2b", text="#f3f3f3", muted="#9ca3af",
                 accent="#60a5fa", drop="#222a38", drop_hover="#2b3a55",
                 drop_border="#4b6aa8", zebra="#262626", ghost_fg="#0b1220",
                 side="#202020", side_hover="#2c2c2c", side_sel="#2b3a55"),
}


class Theme:
    name = "light"
    listeners: list = []


def pal() -> dict:
    return PALETTES[Theme.name]


def system_theme() -> str:
    """Windows'un uygulama temasını (açık/koyu) okur."""
    try:
        import winreg

        k = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        )
        light, _typ = winreg.QueryValueEx(k, "AppsUseLightTheme")
        return "light" if light else "dark"
    except Exception:
        return "light"


def on_theme(cb):
    """Tema değişince cb() çağrılır (ve hemen bir kez)."""
    Theme.listeners.append(cb)
    cb()


def set_theme(root, name: str):
    Theme.name = name
    sv_ttk.set_theme(name, root)
    s = ttk.Style(root)
    s.configure("Treeview", rowheight=36)
    s.configure("Treeview.Heading", font=("Segoe UI Semibold", 10))
    s.configure("Big.Accent.TButton", font=("Segoe UI Semibold", 12), padding=(28, 10))
    s.configure("Title.TLabel", font=("Segoe UI Semibold", 20))
    s.configure("Muted.TLabel", foreground=pal()["muted"])
    s.configure("Error.TLabel", foreground="#dc2626" if Theme.name == "light" else "#f87171")
    s.configure("Section.TLabel", font=("Segoe UI Semibold", 10))
    root.configure(bg=pal()["bg"])
    for cb in list(Theme.listeners):
        try:
            cb()
        except tk.TclError:
            Theme.listeners.remove(cb)  # pencere kapanmış


def style_tree(tree: ttk.Treeview):
    """Zebra satırlar; tema değişince renkleri yeniler."""
    def apply():
        tree.tag_configure("odd", background=pal()["zebra"])
        tree.tag_configure("even", background="")
    on_theme(apply)


def row_tag(i: int) -> str:
    return "odd" if i % 2 else "even"


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return ""


class DropZone(tk.Canvas):
    """Kesik çizgili, yuvarlak köşeli sürükle-bırak alanı."""

    def __init__(self, master, text: str, command, height: int = 112):
        super().__init__(master, height=height, highlightthickness=0, bd=0, cursor="hand2")
        self._text = text
        self._hover = False
        self._drag = False
        self._h = height
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", lambda e: command())
        self.bind("<Enter>", lambda e: self._set("_hover", True))
        self.bind("<Leave>", lambda e: self._set("_hover", False))
        on_theme(self.redraw)

    def _set(self, attr, val):
        setattr(self, attr, val)
        self.redraw()

    def set_text(self, text: str):
        self._text = text
        self.redraw()

    def set_drag(self, on: bool):
        self._set("_drag", on)

    def redraw(self):
        try:
            self.delete("all")
            p = pal()
            self.configure(bg=p["bg"])
            w, h = max(self.winfo_width(), 50), self._h
            hot = self._hover or self._drag
            r, m = 16, 3
            x0, y0, x1, y1 = m, m, w - m, h - m
            pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
                   x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
            self.create_polygon(
                pts, smooth=True, splinesteps=16,
                fill=p["drop_hover"] if hot else p["drop"],
                outline=p["accent"] if hot else p["drop_border"], width=2, dash=(7, 5),
            )
            icon = "⬇" if self._drag else "📄"
            if h < 70:  # çok alçak: tek satır
                self.create_text(w / 2, h / 2, text=icon + "  " + self._text.replace("\n", " "),
                                 font=("Segoe UI", 11), fill=p["text"])
            else:
                small = h < 110
                self.create_text(w / 2, 22 if small else 28, text=icon, fill=p["accent"],
                                 font=("Segoe UI Emoji", 15 if small else 20))
                self.create_text(w / 2, 40 if small else 54, text=self._text, justify="center",
                                 anchor="n", font=("Segoe UI", 10 if small else 11), fill=p["text"])
        except tk.TclError:
            pass


class DragReorderMixin:
    """Treeview'de satırları fareyle sürükleyerek sıralama.

    Beklenen: self.tree (Treeview, iid = satır indeksi), self.items (dict listesi,
    her birinde "path"), self._selected(), self._refresh(keep=[...]).
    """

    def _setup_drag(self):
        self._drag = None
        self._ghost = None
        self._line = tk.Frame(self.tree, height=3)
        on_theme(lambda: self._line.configure(bg=pal()["accent"]))
        self.tree.bind("<ButtonPress-1>", self._drag_start)
        self.tree.bind("<B1-Motion>", self._drag_motion)
        self.tree.bind("<ButtonRelease-1>", self._drag_end)

    def _drag_start(self, e):
        self._drag = None
        row = self.tree.identify_row(e.y)
        if not row or self.tree.identify_region(e.x, e.y) != "cell":
            return
        if e.state & 0x0005:  # Shift/Ctrl: normal çoklu seçim
            return
        self._drag = {"row": int(row), "y0": e.y, "active": False, "slot": None}
        if row in self.tree.selection():
            return "break"  # çoklu seçimi koru, birlikte taşınabilsin

    def _slot_at(self, y: int) -> int:
        n = len(self.items)
        row = self.tree.identify_row(y)
        if row:
            bb = self.tree.bbox(row)
            i = int(row)
            return i + 1 if bb and y > bb[1] + bb[3] / 2 else i
        last = self.tree.bbox(str(n - 1))
        if last:
            return n if y >= last[1] + last[3] else 0
        return n if y > self.tree.winfo_height() / 2 else 0

    def _show_line(self, slot: int):
        n = len(self.items)
        bb = self.tree.bbox(str(slot)) if slot < n else self.tree.bbox(str(n - 1))
        if not bb:
            self._line.place_forget()
            return
        y = bb[1] if slot < n else bb[1] + bb[3]
        self._line.place(x=0, y=max(y - 1, 0), relwidth=1, height=3)

    def _drag_motion(self, e):
        d = self._drag
        if not d:
            return
        if not d["active"]:
            if abs(e.y - d["y0"]) < 5:
                return
            d["active"] = True
            if str(d["row"]) not in self.tree.selection():
                self.tree.selection_set(str(d["row"]))
            self.tree.configure(cursor="fleur")
            self._make_ghost()
        self._move_ghost(e)
        if e.y < 28:
            self.tree.yview_scroll(-1, "units")
        elif e.y > self.tree.winfo_height() - 28:
            self.tree.yview_scroll(1, "units")
        d["slot"] = self._slot_at(e.y)
        self._show_line(d["slot"])

    def _make_ghost(self):
        """İmleci takip eden, sürüklenen dosyanın adını gösteren küçük etiket."""
        sel = self._selected()
        if not sel:
            return
        name = Path(self.items[sel[0]]["path"]).name
        if len(name) > 40:
            name = name[:37] + "…"
        text = f"📄 {name}" + (_("   (+{n} dosya)").format(n=len(sel) - 1) if len(sel) > 1 else "")
        g = tk.Toplevel(self)
        g.overrideredirect(True)
        g.attributes("-topmost", True)
        try:
            g.attributes("-alpha", 0.92)
        except tk.TclError:
            pass
        tk.Label(g, text=text, bg=pal()["accent"], fg=pal()["ghost_fg"],
                 font=("Segoe UI Semibold", 10), padx=14, pady=7).pack()
        self._ghost = g

    def _move_ghost(self, e):
        if self._ghost:
            self._ghost.geometry(f"+{e.x_root + 16}+{e.y_root + 12}")

    def _kill_ghost(self):
        if self._ghost:
            self._ghost.destroy()
        self._ghost = None

    def _drag_end(self, e):
        d, self._drag = self._drag, None
        self._kill_ghost()
        self._line.place_forget()
        self.tree.configure(cursor="")
        if not d:
            return
        row = str(d["row"])
        if not d["active"]:
            # Sürüklenmeden tıklandı: çoklu seçimde sadece bu satırı seç
            if len(self.tree.selection()) > 1 and row in self.tree.selection():
                self.tree.selection_set(row)
            return
        sel = self._selected()
        s = d["slot"]
        if not sel or s is None:
            return
        chosen = set(sel)
        moving = [self.items[i] for i in sel]
        rest = [it for i, it in enumerate(self.items) if i not in chosen]
        pos = s - sum(1 for i in sel if i < s)
        self.items = rest[:pos] + moving + rest[pos:]
        self._refresh(keep=list(range(pos, pos + len(moving))))
