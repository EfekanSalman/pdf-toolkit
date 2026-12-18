# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""PDF Araçları - birleştir, böl, düzenle, dönüştür, sıkıştır, şifrele, karart, imzala, OCR ve dahası.

Sol kenar çubuğunda araçlar gruplanır; hangi araçların görüneceğini kullanıcı Ayarlar'dan seçer.
Sekmeler ilk açıldıklarında oluşturulur (hızlı açılış).
"""
from __future__ import annotations

import json
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from tkinterdnd2 import TkinterDnD

import i18n
import parallel
import shell_integration
from convert_tab import ConvertTab
from editor_tab import PageEditorTab
from extra_tabs import ExtractTab, LayoutTab, PrivacyTab, RedactTab
from merge_tab import MergeTab
from more_tabs import CompareTab, FormTab, TocTab, WatchTab
from sign_tab import SignTab
from tool_tabs import CompressTab, ImageTab, OcrTab, SecurityTab, SplitTab, StampTab
from i18n import _
from ui_common import Theme, on_theme, pal, set_theme, system_theme

SETTINGS = Path(os.environ.get("APPDATA", Path.home())) / "PDFAraclari" / "settings.json"

# (grup, [(anahtar, sınıf, başlık, açıklama)])
GROUPS = [
    (_("Düzenle"), [
        ("merge", MergeTab, _("Birleştir"), _("PDF'leri sırala ve tek dosya yap")),
        ("split", SplitTab, _("Böl"), _("Sayfa sayfa ya da aralıklara ayır")),
        ("editor", PageEditorTab, _("Sayfalar"), _("Sırala, döndür, sil, çoğalt")),
        ("layout", LayoutTab, _("Sayfa düzeni"), _("Kâğıda 2/4 sayfa, A4'e eşitle, kırp, kitapçık")),
        ("toc", TocTab, _("Yer imleri"), _("İçindekiler ekle ve düzenle")),
    ]),
    (_("Dönüştür"), [
        ("convert", ConvertTab, _("Dönüştür"), _("Word, Excel, PowerPoint, resim, HEIC")),
        ("extract", ExtractTab, _("İçerik çıkar"), _("Resimler, tablolar (Excel), ekler")),
        ("ocr", OcrTab, _("OCR"), _("Taranmış PDF'i metne çevir")),
    ]),
    (_("Küçült"), [
        ("compress", CompressTab, _("PDF sıkıştır"), _("PDF boyutunu küçült")),
        ("image", ImageTab, _("Resim küçült"), _("PNG / JPG / WebP / HEIC")),
    ]),
    (_("Güvenlik ve gizlilik"), [
        ("security", SecurityTab, _("Şifre"), _("AES-256 şifre koy / kaldır")),
        ("redact", RedactTab, _("Karart"), _("TC no, IBAN, isim… kalıcı sil")),
        ("privacy", PrivacyTab, _("Bilgi temizle"), _("Yazar, konum (GPS), kamera bilgisi")),
    ]),
    (_("İmza ve form"), [
        ("sign", SignTab, _("İmza"), _("Görsel imza yerleştir")),
        ("stamp", StampTab, _("Damga"), _("Filigran ve sayfa numarası")),
        ("form", FormTab, _("Form doldur"), _("Doldurulabilir PDF formları")),
    ]),
    (_("Diğer"), [
        ("compare", CompareTab, _("Karşılaştır"), _("İki sürüm arasındaki farklar")),
        ("watch", WatchTab, _("Klasör izle"), _("Klasöre atılanı otomatik işle")),
    ]),
]
TOOLS = {k: (cls, title, desc) for _g, items in GROUPS for k, cls, title, desc in items}
BASIC = ["merge", "split", "editor", "convert", "compress", "image", "security", "sign"]
SKIP_VARS = ("status", "page_no")


# ----------------------------------------------------------------- ayarlar
def load_settings() -> dict:
    try:
        d = json.loads(SETTINGS.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(d: dict):
    try:
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        tmp = SETTINGS.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, SETTINGS)
    except OSError:
        pass


def load_theme() -> str:
    t = load_settings().get("theme")
    return t if t in ("light", "dark") else system_theme()


def tab_vars(tab) -> dict:
    """Sekmedeki hatırlanacak Tk değişkenleri (şifreler ve durum yazıları hariç)."""
    skip = SKIP_VARS + tuple(getattr(tab, "NO_SAVE", ()))
    out = {}
    for name, v in vars(tab).items():
        if isinstance(v, tk.Variable) and name not in skip and not any(
                s in name.lower() for s in ("pw", "pass", "sifre")):
            out[name] = v
        elif isinstance(v, dict) and name in ("pat", "fields"):  # Karart / Bilgi temizle seçenek grupları
            for k, vv in v.items():
                if isinstance(vv, tk.Variable):
                    out[f"{name}.{k}"] = vv
        elif isinstance(v, list) and name == "mm":
            for k, vv in enumerate(v):
                if isinstance(vv, tk.Variable):
                    out[f"{name}.{k}"] = vv
    return out


# ----------------------------------------------------------------- kenar çubuğu
class Sidebar(tk.Frame):
    def __init__(self, master, on_select):
        super().__init__(master, width=212)
        self.pack_propagate(False)
        self.on_select = on_select
        self.items: dict[str, tk.Label] = {}
        self.current = None
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, width=212)
        self.canvas.pack(fill="both", expand=True)
        self.inner = tk.Frame(self.canvas)
        self.win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw", width=212)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        for w in (self.canvas, self.inner):
            w.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._wheel))
            w.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))
        on_theme(self._theme)

    def _wheel(self, e):
        if self.inner.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(int(-e.delta / 120), "units")

    def build(self, visible: list[str]):
        for w in self.inner.winfo_children():
            w.destroy()
        self.items.clear()
        self.headers = []
        for group, items in GROUPS:
            keys = [k for k, *_r in items if k in visible]
            if not keys:
                continue
            h = tk.Label(self.inner, text=group, anchor="w", font=("Segoe UI Semibold", 9), padx=18,
                         pady=0)
            h.pack(fill="x", pady=(8 if self.headers else 4, 1))
            self.headers.append(h)
            for k in keys:
                lbl = tk.Label(self.inner, text=TOOLS[k][1], anchor="w", font=("Segoe UI", 10), padx=22,
                               pady=4, cursor="hand2")
                lbl.pack(fill="x", padx=8)
                lbl.bind("<Button-1>", lambda e, k=k: self.on_select(k))
                lbl.bind("<Enter>", lambda e, k=k: self._hover(k, True))
                lbl.bind("<Leave>", lambda e, k=k: self._hover(k, False))
                self.items[k] = lbl
        self._theme()

    def _hover(self, k, on):
        if k != self.current and k in self.items:
            self.items[k].configure(bg=pal()["side_hover"] if on else pal()["side"])

    def select(self, k):
        self.current = k
        self._theme()

    def _theme(self):
        p = pal()
        try:
            for w in (self, self.canvas, self.inner):
                w.configure(bg=p["side"])
            for h in getattr(self, "headers", []):
                h.configure(bg=p["side"], fg=p["muted"])
            for k, lbl in self.items.items():
                sel = k == self.current
                lbl.configure(bg=p["side_sel"] if sel else p["side"], fg=p["accent"] if sel else p["text"],
                              font=("Segoe UI Semibold" if sel else "Segoe UI", 10))
        except tk.TclError:
            pass


# ----------------------------------------------------------------- ayarlar penceresi
class SettingsDialog(tk.Toplevel):
    def __init__(self, app: "App"):
        super().__init__(app)
        self.app = app
        self.title(_("Ayarlar"))
        self.transient(app)
        self.resizable(False, False)
        self.configure(bg=pal()["bg"])
        body = ttk.Frame(self, padding=(22, 18))
        body.pack(fill="both", expand=True)

        ttk.Label(body, text=_("Görünen araçlar"), style="Section.TLabel").pack(anchor="w")
        ttk.Label(body, text=_("Kullanmadığınız araçları gizleyin; kenar çubuğu sadeleşir. İstediğiniz zaman geri açabilirsiniz."),
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 8))
        grid = ttk.Frame(body)
        grid.pack(fill="x")
        self.checks: dict[str, tk.BooleanVar] = {}
        for gi, (group, items) in enumerate(GROUPS):
            col = ttk.Frame(grid)
            col.grid(row=gi // 3, column=gi % 3, sticky="nw", padx=(0, 28), pady=(0, 12))
            ttk.Label(col, text=group, style="Muted.TLabel").pack(anchor="w")
            for k, _cls, title, desc in items:
                v = tk.BooleanVar(value=k in app.visible)
                self.checks[k] = v
                ttk.Checkbutton(col, text=title, variable=v, command=self._apply).pack(anchor="w", pady=1)
        r = ttk.Frame(body)
        r.pack(fill="x", pady=(0, 6))
        ttk.Button(r, text=_("Hepsini göster"), command=lambda: self._set_all(list(TOOLS))).pack(side="left")
        ttk.Button(r, text=_("Sadece temel araçlar"), command=lambda: self._set_all(BASIC)).pack(side="left", padx=8)

        ttk.Separator(body).pack(fill="x", pady=12)
        ttk.Label(body, text=_("Seçenekler"), style="Section.TLabel").pack(anchor="w")
        self.remember = tk.BooleanVar(value=app.remember)
        r = ttk.Frame(body)
        r.pack(fill="x", pady=(6, 0))
        ttk.Checkbutton(r, text=_("Seçimlerimi hatırla (kalite, klasör, dil… bir sonraki açılışta aynı gelsin)"),
                        variable=self.remember, command=self._remember).pack(side="left")
        ttk.Button(r, text=_("Kayıtlı seçimleri sıfırla"), command=self._reset).pack(side="right")
        r = ttk.Frame(body)
        r.pack(fill="x", pady=(10, 0))
        ttk.Label(r, text="Dil / Language").pack(side="left")
        self.lang = tk.StringVar(value=i18n.LANGUAGES[app.language])
        cb = ttk.Combobox(r, textvariable=self.lang, values=list(i18n.LANGUAGES.values()), state="readonly", width=12)
        cb.pack(side="left", padx=10)
        cb.bind("<<ComboboxSelected>>", lambda e: self._language())

        ttk.Separator(body).pack(fill="x", pady=12)
        ttk.Label(body, text="Windows", style="Section.TLabel").pack(anchor="w")
        self.win_rows = ttk.Frame(body)
        self.win_rows.pack(fill="x", pady=(6, 0))
        self._win_rows()

        ttk.Button(body, text=_("Kapat"), style="Accent.TButton", command=self.destroy).pack(anchor="e", pady=(16, 0))
        self.grab_set()

    def _set_all(self, keys):
        for k, v in self.checks.items():
            v.set(k in keys)
        self._apply()

    def _apply(self):
        vis = [k for k, v in self.checks.items() if v.get()]
        if not vis:
            messagebox.showwarning(_("En az bir araç"), _("En az bir aracı açık bırakın."), parent=self)
            self.checks["merge"].set(True)
            vis = ["merge"]
        self.app.set_visible(vis)

    def _remember(self):
        self.app.remember = self.remember.get()
        self.app.persist()

    def _reset(self):
        if messagebox.askyesno(_("Sıfırla"), _("Kayıtlı seçimler silinsin mi? (Uygulama bir sonraki açılışta varsayılanlarla gelir.)"),
                               parent=self):
            self.app.saved_tabs = {}
            self.app.reset_tabs = True
            self.app.persist()

    def _language(self):
        code = next(k for k, v in i18n.LANGUAGES.items() if v == self.lang.get())
        if code == self.app.language:
            return
        self.app.language = code
        self.app.persist()
        if messagebox.askyesno("Dil / Language", "Dil değişikliği için uygulama yeniden başlatılsın mı?\n\n"
                               "Restart the app now to apply the new language?", parent=self):
            self.destroy()
            self.app.restart()

    def _win_rows(self):
        for w in self.win_rows.winfo_children():
            w.destroy()
        rows = [
            (_("PDF'lere sağ tıklayınca 'PDF Araçları ile …' seçenekleri"), shell_integration.is_installed(),
             self._toggle_menu),
            (_("Masaüstü kısayolu"), shell_integration.has_shortcut("desktop"), lambda: self._toggle_sc("desktop")),
            (_("Başlat menüsü kısayolu"), shell_integration.has_shortcut("start"), lambda: self._toggle_sc("start")),
        ]
        for text, on, cmd in rows:
            r = ttk.Frame(self.win_rows)
            r.pack(fill="x", pady=3)
            ttk.Label(r, text=("✓  " if on else "–  ") + text).pack(side="left")
            ttk.Button(r, text=_("Kaldır") if on else _("Ekle"), width=9, command=cmd).pack(side="right")

    def _toggle_menu(self):
        try:
            if shell_integration.is_installed():
                shell_integration.uninstall()
            else:
                shell_integration.install()
        except OSError as e:
            messagebox.showerror(_("Hata"), str(e), parent=self)
        self._win_rows()

    def _toggle_sc(self, where):
        try:
            if shell_integration.has_shortcut(where):
                shell_integration.remove_shortcut(where)
            else:
                shell_integration.make_shortcut(where)
        except Exception as e:
            messagebox.showerror(_("Hata"), _("Kısayol oluşturulamadı: {e}").format(e=e), parent=self)
        self._win_rows()


# ----------------------------------------------------------------- ana pencere
class App(TkinterDnD.Tk):
    def __init__(self, initial: tuple[str, list[str]] | None = None):
        super().__init__()
        self.settings = load_settings()
        self.title(_("PDF Araçları"))
        self._housekeeping()
        self.geometry(self.settings.get("geometry") or "1240x860")
        self.minsize(1080, 700)
        try:
            self.iconbitmap(shell_integration.app_icon())
        except Exception:
            pass
        set_theme(self, load_theme())
        self.remember: bool = self.settings.get("remember", True)
        self.language = i18n.LANG
        self.tabs_key = f"tabs_{i18n.LANG}"
        saved = self.settings.get(self.tabs_key) or (self.settings.get("tabs", {}) if i18n.LANG == "tr" else {})
        self.saved_tabs: dict = saved if self.remember else {}
        self.reset_tabs = False
        vis = [k for k in self.settings.get("visible", list(TOOLS)) if k in TOOLS]
        new = [k for k in TOOLS if k not in self.settings.get("known", list(TOOLS))]
        self.visible: list[str] = vis + new or list(TOOLS)  # yeni eklenen araçlar görünür gelir

        head = ttk.Frame(self, padding=(22, 12, 22, 8))
        head.pack(fill="x")
        ttk.Label(head, text="📑  " + _("PDF Araçları"), style="Title.TLabel").pack(side="left")
        self.theme_btn = ttk.Button(head, command=self.toggle_theme, width=12)
        self.theme_btn.pack(side="right")
        ttk.Button(head, text="⚙  " + _("Ayarlar"), command=self.open_settings).pack(side="right", padx=8)

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        self.sidebar = Sidebar(body, self.select)
        self.sidebar.pack(side="left", fill="y")
        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)
        self.tool_head = ttk.Frame(right, padding=(18, 10, 18, 0))
        self.tool_head.pack(fill="x")
        self.tool_title = ttk.Label(self.tool_head, text="", font=("Segoe UI Semibold", 15))
        self.tool_title.pack(side="left")
        self.tool_desc = ttk.Label(self.tool_head, text="", style="Muted.TLabel")
        self.tool_desc.pack(side="left", padx=12, pady=(5, 0))
        self.content = ttk.Frame(right)
        self.content.pack(fill="both", expand=True)

        self.tabs: dict[str, ttk.Frame] = {}
        self.current: str | None = None
        self.sidebar.build(self.visible)

        self.bind("<Control-o>", lambda e: self._ctrl_o())
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._update_theme_btn()
        last = self.settings.get("last")
        self.select(last if last in self.visible else self.visible[0])
        if initial:
            self.after(250, lambda: self.open_with(*initial))
        if shell_integration.is_installed():  # yeni menü öğeleri varsa ekle
            try:
                shell_integration.install()
            except OSError:
                pass

    # ----- araçlar -----
    def tab(self, key: str):
        """Sekmeyi (gerekirse oluşturup) döner."""
        if key not in self.tabs:
            cls = TOOLS[key][0]
            t = cls(self.content)
            self.tabs[key] = t
            self._restore(key, t)
        return self.tabs[key]

    def select(self, key: str):
        if key not in TOOLS:
            return
        t = self.tab(key)
        if self.current and self.current != key:
            self.tabs[self.current].pack_forget()
        t.pack(fill="both", expand=True)
        self.current = key
        _cls, title, desc = TOOLS[key]
        self.tool_title.configure(text=title)
        self.tool_desc.configure(text=desc)
        self.sidebar.select(key)
        if key in ("editor", "convert", "ocr"):   # sayfa işleri yoğun: süreçleri önceden hazırla
            self.after(200, parallel.warm)

    def set_visible(self, keys: list[str]):
        self.visible = [k for k in TOOLS if k in keys]
        self.sidebar.build(self.visible)
        if self.current not in self.visible:
            self.select(self.visible[0])
        else:
            self.sidebar.select(self.current)
        self.persist()

    # ----- seçimleri hatırla -----
    def _restore(self, key, tab):
        saved = self.saved_tabs.get(key) or {}
        for name, var in tab_vars(tab).items():
            if name in saved:
                try:
                    var.set(saved[name])
                except (tk.TclError, ValueError):
                    pass
        for hook in ("after_restore", "_mode_changed", "_on_mode", "_on_size"):
            fn = getattr(tab, hook, None)
            if fn and saved:
                try:
                    fn()
                except Exception:
                    pass

    def persist(self):
        d = load_settings()
        d.update({"theme": Theme.name, "visible": self.visible, "known": list(TOOLS), "language": self.language,
                  "remember": self.remember, "last": self.current})
        try:
            if self.state() == "normal":
                d["geometry"] = self.geometry()
        except tk.TclError:
            pass
        if self.remember and not self.reset_tabs:
            tabs = dict(self.saved_tabs)
            for key, t in self.tabs.items():
                try:
                    tabs[key] = {n: v.get() for n, v in tab_vars(t).items()}
                except tk.TclError:
                    pass
            d[self.tabs_key] = tabs
        else:
            d.pop(self.tabs_key, None)
        d.pop("tabs", None)  # eski (dil öncesi) kayıt
        save_settings(d)

    def restart(self):
        """Dil değişikliği için uygulamayı yeniden başlatır."""
        import subprocess

        self.on_close()
        subprocess.Popen([shell_integration.gui_python(), str(shell_integration.LAUNCHER)],
                         cwd=str(shell_integration.ROOT))

    def _housekeeping(self):
        """Kullanılmayan işlemci havuzunu kapatır (boşta bellek tutmasın)."""
        parallel.idle_shutdown(90)
        self.after(30000, self._housekeeping)

    def on_close(self):
        w = self.tabs.get("watch")
        if w is not None and w.stop_ev:
            w.stop_ev.set()
        self.persist()
        parallel.shutdown()
        self.destroy()

    # ----- dışarıdan (sağ tık / komut satırı) açma -----
    def open_with(self, tab_key: str, files: list[str]):
        if tab_key not in TOOLS:
            return
        self.select(tab_key)
        tab = self.tabs[tab_key]
        if files and hasattr(tab, "add_paths"):
            tab.add_paths(files)
        self.lift()
        self.focus_force()

    def _ctrl_o(self):
        tab = self.tabs.get(self.current)
        fn = getattr(tab, "add_files", None) or getattr(tab, "open_dialog", None)
        if fn:
            fn()

    # ----- tema / ayarlar -----
    def _update_theme_btn(self):
        self.theme_btn.configure(text=_("Koyu tema") if Theme.name == "light" else _("Açık tema"))

    def toggle_theme(self):
        set_theme(self, "dark" if Theme.name == "light" else "light")
        self._update_theme_btn()
        self.persist()

    def open_settings(self):
        SettingsDialog(self)


def run(argv: list[str]):
    """argv: [--ctx] [--tab anahtar] [dosyalar...]"""
    ctx = "--ctx" in argv
    tab = None
    files: list[str] = []
    it = iter([a for a in argv if a != "--ctx"])
    for a in it:
        if a == "--tab":
            tab = next(it, None)
        else:
            files.append(a)
    if ctx and tab and files:
        files = shell_integration.collect(tab, files[0])
        if files is None:  # başka süreç lider; o açacak
            return
    initial = (tab or "merge", files) if (tab or files) else None
    App(initial).mainloop()


if __name__ == "__main__":
    run(sys.argv[1:])
