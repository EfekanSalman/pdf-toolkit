# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Böl, Sıkıştır, Şifre, Damga (filigran + sayfa numarası) ve OCR sekmeleri."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk

import imagetools
import pdftools
from batch_tab import BatchTab
from i18n import _
from ui_common import human_size


def _row(parent, pady=(8, 0)):
    f = ttk.Frame(parent)
    f.pack(fill="x", pady=pady)
    return f


# ------------------------------------------------------------------ BÖL
class SplitTab(BatchTab):
    KEY = "split"
    RUN_TEXT = _("Böl")
    OUT_HINT = _("Çok parçalıysa, çıktılar 'dosyaadı_bolunmus' klasörüne konur.")

    def build_options(self, f):
        self.mode = tk.StringVar(value="ranges")
        self.value = tk.StringVar()
        r = _row(f, (0, 0))
        for text, v in [(_("Her sayfa ayrı dosya"), "each"), (_("Her N sayfada bir"), "every"),
                        (_("Aralıklara göre"), "ranges"), (_("Seçili sayfaları tek dosyaya çıkar"), "extract")]:
            ttk.Radiobutton(r, text=text, value=v, variable=self.mode,
                            command=self._mode_changed).pack(side="left", padx=(0, 16))
        r2 = _row(f)
        self.value_label = ttk.Label(r2, text="", style="Section.TLabel")
        self.value_label.pack(side="left")
        self.value_entry = ttk.Entry(r2, textvariable=self.value, width=26)
        self.value_entry.pack(side="left", padx=10)
        self.hint = ttk.Label(r2, text="", style="Muted.TLabel")
        self.hint.pack(side="left")
        self._mode_changed()

    def _mode_changed(self):
        m = self.mode.get()
        label, hint = {
            "each": ("", _("Her sayfa kendi PDF dosyası olur.")),
            "every": (_("Sayfa sayısı (N)"), _("Örnek: 5 → 5'er sayfalık parçalar.")),
            "ranges": (_("Aralıklar"), _("Virgülle ayırın, her biri ayrı dosya: 1-3, 4-6, 9")),
            "extract": (_("Sayfalar"), _("Hepsi tek PDF olur. Örnek: 2, 5-7")),
        }[m]
        self.value_label.configure(text=label)
        self.hint.configure(text=hint)
        self.value_entry.configure(state="disabled" if m == "each" else "normal")

    def validate(self):
        m, v = self.mode.get(), self.value.get().strip()
        if m == "every" and not v.isdigit():
            return _("N için bir sayı yazın (örn: 5).")
        if m in ("ranges", "extract") and not v:
            return _("Sayfa aralığını yazın (örn: 1-3, 4-6).")

    def snapshot(self):
        return {"mode": self.mode.get(), "value": self.value.get().strip()}

    def process(self, path, out_dir, ctx, pw, say):
        return pdftools.split_pdf(path, out_dir, ctx["mode"], ctx["value"], pw, say)


# ------------------------------------------------------------------ SIKIŞTIR
class CompressTab(BatchTab):
    KEY = "compress"
    RUN_TEXT = _("Sıkıştır")
    OUT_HINT = _("Çıktı 'dosyaadı_kucuk.pdf' olur, asıl dosyanıza dokunulmaz.")

    def build_options(self, f):
        self.level = tk.StringVar(value="medium")
        ttk.Label(f, text=_("Sıkıştırma düzeyi"), style="Section.TLabel").pack(anchor="w")
        for text, v, hint in [
            (_("Hafif"), "light", _("kalite kaybı yok, sadece gereksiz veriyi temizler")),
            (_("Orta (önerilen)"), "medium", _("büyük resimleri ekranda/yazıcıda rahat okunacak boyuta indirir")),
            (_("Güçlü"), "strong", _("en küçük dosya, resim kalitesi gözle görülür düşer")),
        ]:
            r = _row(f, (4, 0))
            ttk.Radiobutton(r, text=text, value=v, variable=self.level, width=16).pack(side="left")
            ttk.Label(r, text=hint, style="Muted.TLabel").pack(side="left")

    def snapshot(self):
        return {"level": self.level.get()}

    def process(self, path, out_dir, ctx, pw, say):
        say(_("Sıkıştırılıyor: {name}").format(name=Path(path).name))
        r = pdftools.compress_pdf(path, out_dir, ctx["level"], pw)
        name = Path(path).name
        if r.out is None:
            if ctx["level"] == "light":  # Hafif düzey yalnız yapıyı temizler; taranmışlarda kazanç olmaz
                return [], _("{name}: küçülmedi ({size}), yeni dosya yazılmadı. 'Hafif' bu dosyada kazandırmıyor; "
                             "'Orta' düzeyini deneyin.").format(name=name, size=human_size(r.before))
            return [], _("{name}: küçülmedi ({size}), yeni dosya yazılmadı.").format(name=name, size=human_size(r.before))
        pct = 100 * (1 - r.after / r.before)
        return [r.out], _("{name}: {before} → {after} (%{pct} küçüldü)").format(
            name=name, before=human_size(r.before), after=human_size(r.after), pct=f"{pct:.0f}")


# ------------------------------------------------------------------ RESİM KÜÇÜLT
class ImageTab(BatchTab):
    KEY = "image"
    EXTS = imagetools.IMAGE_EXTS
    ASK_PDF = False
    DROP_TEXT = _("Resimleri buraya sürükleyin\n(PNG, JPG, WebP, HEIC, BMP, TIFF)")
    RUN_TEXT = _("Küçült")
    OUT_HINT = _("Çıktı 'dosyaadı_kucuk.jpg / .png / .webp' olur, asıl resminize dokunulmaz.")
    FORMATS = {_("Aynı kalsın"): "auto", _("WebP (önerilen)"): "webp", _("AVIF (en küçük)"): "avif",
               "JPG": "jpg", _("PNG (kayıpsız)"): "png"}
    SIDES = {_("Olduğu gibi"): 0, "3840 px (4K)": 3840, "2560 px": 2560, "1920 px (Full HD)": 1920,
             "1280 px": 1280, "1024 px": 1024, "800 px": 800}

    def build_options(self, f):
        self.fmt = tk.StringVar(value=_("Aynı kalsın"))
        self.quality = tk.IntVar(value=82)
        self.side = tk.StringVar(value=_("Olduğu gibi"))
        self.target = tk.StringVar()
        self.reduce = tk.BooleanVar(value=False)
        self.priority = tk.StringVar(value="quality")

        r = _row(f, (0, 0))
        ttk.Label(r, text=_("Biçim"), style="Section.TLabel").pack(side="left")
        ttk.Combobox(r, textvariable=self.fmt, values=list(self.FORMATS), state="readonly",
                     width=16).pack(side="left", padx=(10, 18))
        ttk.Label(r, text=_("Kalite"), style="Section.TLabel").pack(side="left")
        ttk.Scale(r, from_=40, to=95, variable=self.quality, length=180).pack(side="left", padx=8)
        self.q_lbl = ttk.Label(r, text="82", width=4)
        self.q_lbl.pack(side="left")
        self.quality.trace_add("write", lambda *a: self.q_lbl.configure(text=str(int(self.quality.get()))))
        ttk.Label(r, text=_("Hedef boyut varsa bu kalitenin altına inmez; sığmazsa önce boyut küçülür"),
                  style="Muted.TLabel").pack(side="left", padx=8)
        ttk.Label(f, text=_("İpucu: fotoğraflarda PNG'yi WebP ya da AVIF'e çevirmek, aynı kalitede 3-5 kat daha küçük "
                          "dosya verir. PNG kayıpsız olduğu için ancak %5-10 küçülür; fazlası için renkleri ezmek "
                          "gerekir ve kalite düşer."), style="Muted.TLabel", wraplength=900,
                  justify="left").pack(anchor="w", pady=(6, 0))

        r = _row(f)
        ttk.Label(r, text=_("En uzun kenar"), style="Section.TLabel").pack(side="left")
        ttk.Combobox(r, textvariable=self.side, values=list(self.SIDES), state="readonly",
                     width=16).pack(side="left", padx=(10, 18))
        ttk.Label(r, text=_("Hedef boyut (MB)"), style="Section.TLabel").pack(side="left")
        ttk.Entry(r, textvariable=self.target, width=8).pack(side="left", padx=8)
        ttk.Label(r, text=_("Boş = yok. Örn: 1  →  1 MB'ın altına indirmeye çalışır"), style="Muted.TLabel").pack(side="left")

        r = _row(f)
        ttk.Label(r, text=_("Hedef boyuta sığmazsa"), style="Section.TLabel").pack(side="left")
        ttk.Radiobutton(r, text=_("Kaliteyi koru, çözünürlüğü azalt (önerilen)"), value="quality",
                        variable=self.priority).pack(side="left", padx=(12, 0))
        ttk.Radiobutton(r, text=_("Çözünürlüğü koru, kaliteyi düşür"), value="resolution",
                        variable=self.priority).pack(side="left", padx=(12, 0))
        r = _row(f)
        ttk.Checkbutton(r, text=_("PNG'de renk sayısını azalt (çok daha küçük, hafif renk kaybı)"),
                        variable=self.reduce, style="Switch.TCheckbutton").pack(side="left")

    def _target_bytes(self) -> int:
        t = self.target.get().strip().replace(",", ".")
        return int(float(t) * 1024 * 1024) if t else 0

    def validate(self):
        try:
            if self._target_bytes() < 0:
                raise ValueError
        except ValueError:
            return _("Hedef boyut bir sayı olmalı (MB), örn: 1 ya da 0,5.")

    def snapshot(self):
        return {"fmt": self.FORMATS[self.fmt.get()], "q": int(self.quality.get()),
                "side": self.SIDES[self.side.get()], "target": self._target_bytes(),
                "reduce": self.reduce.get(), "keep_res": self.priority.get() == "resolution"}

    def process(self, path, out_dir, ctx, pw, say):
        say(_("Küçültülüyor: {name}").format(name=Path(path).name))
        r = imagetools.compress_image(path, out_dir, ctx["fmt"], ctx["q"], ctx["side"],
                                      ctx["target"], ctx["reduce"], ctx["keep_res"])
        name = Path(path).name
        if r.out is None:
            return [], _("{name}: {note} ({size}), yeni dosya yazılmadı.").format(
                name=name, note=r.note, size=human_size(r.before))
        pct = 100 * (1 - r.after / r.before)
        txt = f"{name}: {human_size(r.before)} → {human_size(r.after)} ({r.size[0]}×{r.size[1]}"
        txt += (_(", %{pct} küçüldü)").format(pct=f"{pct:.0f}") if pct >= 0
                else _(", %{pct} büyüdü)").format(pct=f"{-pct:.0f}"))
        if r.note:
            txt += f" — {r.note}"
        if r.out.lower().endswith(".png") and not ctx["target"] and not ctx["reduce"] and pct < 15:
            txt += _(" — PNG kayıpsız olduğu için az küçüldü; çok küçültmek için WebP/AVIF/JPG seçin")
        return [r.out], txt


# ------------------------------------------------------------------ ŞİFRE
class SecurityTab(BatchTab):
    KEY = "security"
    RUN_TEXT = _("Uygula")
    OUT_HINT = _("Çıktı 'dosyaadı_sifreli.pdf' / 'dosyaadı_sifresiz.pdf' olur.")

    def build_options(self, f):
        self.mode = tk.StringVar(value="protect")
        self.pw = tk.StringVar()
        self.pw2 = tk.StringVar()
        self.show = tk.BooleanVar(value=False)
        r = _row(f, (0, 0))
        ttk.Radiobutton(r, text=_("Şifre koy (AES-256)"), value="protect", variable=self.mode,
                        command=self._mode_changed).pack(side="left", padx=(0, 18))
        ttk.Radiobutton(r, text=_("Şifreyi kaldır"), value="unlock", variable=self.mode,
                        command=self._mode_changed).pack(side="left")
        self.pw_box = ttk.Frame(f)
        self.pw_box.pack(fill="x", pady=(8, 0))
        ttk.Label(self.pw_box, text=_("Yeni şifre"), style="Section.TLabel").pack(side="left")
        self.e1 = ttk.Entry(self.pw_box, textvariable=self.pw, show="•", width=20)
        self.e1.pack(side="left", padx=(10, 14))
        ttk.Label(self.pw_box, text=_("Tekrar"), style="Section.TLabel").pack(side="left")
        self.e2 = ttk.Entry(self.pw_box, textvariable=self.pw2, show="•", width=20)
        self.e2.pack(side="left", padx=(10, 14))
        ttk.Checkbutton(self.pw_box, text=_("Göster"), variable=self.show,
                        command=self._toggle_show).pack(side="left")
        self.note = ttk.Label(f, text="", style="Muted.TLabel", wraplength=760, justify="left")
        self.note.pack(anchor="w", pady=(8, 0))
        self._mode_changed()

    def _toggle_show(self):
        ch = "" if self.show.get() else "•"
        self.e1.configure(show=ch)
        self.e2.configure(show=ch)

    def _mode_changed(self):
        if self.mode.get() == "protect":
            self.pw_box.pack(fill="x", pady=(8, 0), before=self.note)
            self.note.configure(
                text=_("Şifreyi unutursanız dosya açılamaz. Şifre dosyanın içine kaydedilmez, bende de tutulmaz."))
        else:
            self.pw_box.pack_forget()
            self.note.configure(
                text=_("Şifreli bir PDF'i listeye eklerken şifresi sorulur; doğru şifreyle kilit kaldırılır. "
                       "Şifresini bilmediğiniz dosyaların kilidi açılamaz."))

    def validate(self):
        if self.mode.get() == "protect":
            if not self.pw.get():
                return _("Bir şifre yazın.")
            if self.pw.get() != self.pw2.get():
                return _("Şifreler aynı değil.")

    def snapshot(self):
        return {"mode": self.mode.get(), "pw": self.pw.get()}

    def process(self, path, out_dir, ctx, pw, say):
        if ctx["mode"] == "protect":
            return [pdftools.protect_pdf(path, out_dir, ctx["pw"], pw)]
        return [pdftools.unlock_pdf(path, out_dir, pw)]


# ------------------------------------------------------------------ DAMGA
class StampTab(BatchTab):
    KEY = "stamp"
    RUN_TEXT = _("Uygula")
    TREE_ROWS = 3
    DROP_HEIGHT = 84
    OUT_HINT = _("Çıktı 'dosyaadı_damgali.pdf' olur, asıl dosyanıza dokunulmaz.")

    def build_options(self, f):
        self.wm_on = tk.BooleanVar(value=True)
        self.wm_text = tk.StringVar(value=_("GİZLİ"))
        self.wm_size = tk.StringVar(value="72")
        self.wm_opacity = tk.IntVar(value=25)
        self.wm_angle = tk.StringVar(value=_("Çapraz ↗"))
        self.wm_color = tk.StringVar(value=_("Kırmızı"))
        self.nm_on = tk.BooleanVar(value=False)
        self.nm_fmt = tk.StringVar(value=_("Sayfa {n} / {N}"))
        self.nm_pos = tk.StringVar(value=_("Alt orta"))
        self.nm_start = tk.StringVar(value="1")
        self.nm_size = tk.StringVar(value="11")
        self.nm_color = tk.StringVar(value=_("Siyah"))
        self.pages = tk.StringVar()

        colors = list(pdftools.COLORS)
        g1 = ttk.LabelFrame(f, text=_(" Filigran "), padding=(10, 6))
        g1.pack(fill="x")
        r = ttk.Frame(g1)
        r.pack(fill="x")
        ttk.Checkbutton(r, text=_("Ekle"), variable=self.wm_on, style="Switch.TCheckbutton").pack(side="left")
        ttk.Label(r, text=_("Metin")).pack(side="left", padx=(16, 4))
        ttk.Entry(r, textvariable=self.wm_text, width=18).pack(side="left")
        ttk.Label(r, text=_("Boyut")).pack(side="left", padx=(12, 4))
        ttk.Spinbox(r, textvariable=self.wm_size, from_=10, to=300, width=5).pack(side="left")
        ttk.Label(r, text=_("Yön")).pack(side="left", padx=(12, 4))
        ttk.Combobox(r, textvariable=self.wm_angle, values=[_("Çapraz ↗"), _("Yatay"), _("Çapraz ↘")],
                     state="readonly", width=9).pack(side="left")
        ttk.Label(r, text=_("Renk")).pack(side="left", padx=(12, 4))
        ttk.Combobox(r, textvariable=self.wm_color, values=colors, state="readonly", width=8).pack(side="left")
        r = ttk.Frame(g1)
        r.pack(fill="x", pady=(6, 0))
        ttk.Label(r, text=_("Saydamlık")).pack(side="left", padx=(78, 6))
        ttk.Scale(r, from_=5, to=100, variable=self.wm_opacity, length=200).pack(side="left")
        self.op_lbl = ttk.Label(r, text="%25", width=5)
        self.op_lbl.pack(side="left", padx=6)
        self.wm_opacity.trace_add("write", lambda *a: self.op_lbl.configure(text=f"%{self.wm_opacity.get()}"))

        g2 = ttk.LabelFrame(f, text=_(" Sayfa numarası "), padding=(10, 6))
        g2.pack(fill="x", pady=(8, 0))
        r = ttk.Frame(g2)
        r.pack(fill="x")
        ttk.Checkbutton(r, text=_("Ekle"), variable=self.nm_on, style="Switch.TCheckbutton").pack(side="left")
        ttk.Label(r, text=_("Biçim")).pack(side="left", padx=(16, 4))
        ttk.Combobox(r, textvariable=self.nm_fmt, width=16,
                     values=["{n}", _("Sayfa {n}"), _("Sayfa {n} / {N}"), "- {n} -", "{n} / {N}"]).pack(side="left")
        ttk.Label(r, text=_("Konum")).pack(side="left", padx=(12, 4))
        ttk.Combobox(r, textvariable=self.nm_pos, values=pdftools.POSITIONS, state="readonly",
                     width=9).pack(side="left")
        ttk.Label(r, text=_("İlk no")).pack(side="left", padx=(12, 4))
        ttk.Spinbox(r, textvariable=self.nm_start, from_=0, to=9999, width=5).pack(side="left")
        ttk.Label(r, text=_("Boyut")).pack(side="left", padx=(12, 4))
        ttk.Spinbox(r, textvariable=self.nm_size, from_=6, to=48, width=4).pack(side="left")
        ttk.Label(r, text=_("Renk")).pack(side="left", padx=(12, 4))
        ttk.Combobox(r, textvariable=self.nm_color, values=colors, state="readonly", width=8).pack(side="left")

        r = _row(f)
        ttk.Label(r, text=_("Uygulanacak sayfalar"), style="Section.TLabel").pack(side="left")
        ttk.Entry(r, textvariable=self.pages, width=18).pack(side="left", padx=10)
        ttk.Label(r, text=_("Boş = hepsi.   Örnek: 1-3, 5, 8-"), style="Muted.TLabel").pack(side="left")

    def validate(self):
        if not (self.wm_on.get() or self.nm_on.get()):
            return _("Filigran ya da sayfa numarasından en az birini açın.")
        try:
            if self.wm_on.get():
                if not self.wm_text.get().strip():
                    return _("Filigran metnini yazın.")
                float(self.wm_size.get())
            if self.nm_on.get():
                int(self.nm_start.get())
                float(self.nm_size.get())
        except ValueError:
            return _("Boyut ve başlangıç numarası sayı olmalı.")

    def snapshot(self):
        wm = nm = None
        if self.wm_on.get():
            ang = {_("Çapraz ↗"): 45, _("Yatay"): 0, _("Çapraz ↘"): -45}[self.wm_angle.get()]
            wm = dict(text=self.wm_text.get().strip(), size=float(self.wm_size.get()),
                      opacity=self.wm_opacity.get() / 100, angle=ang, color=self.wm_color.get())
        if self.nm_on.get():
            nm = dict(fmt=self.nm_fmt.get(), pos=self.nm_pos.get(), start=int(self.nm_start.get()),
                      size=float(self.nm_size.get()), color=self.nm_color.get(), margin=28)
        return {"wm": wm, "nm": nm, "pages": self.pages.get().strip()}

    def process(self, path, out_dir, ctx, pw, say):
        say(_("Uygulanıyor: {name}").format(name=Path(path).name))
        return [pdftools.stamp_pdf(path, out_dir, watermark=ctx["wm"], numbers=ctx["nm"],
                                   ranges=ctx["pages"], password=pw)]


# ------------------------------------------------------------------ OCR
class OcrTab(BatchTab):
    KEY = "ocr"
    RUN_TEXT = _("Metni tanı")
    TREE_ROWS = 4
    OUT_HINT = _("Çıktı 'dosyaadı_ocr.pdf' (ya da .docx / .txt) olur. Büyük/çok sayfalı dosyalar yavaştır.")
    LANG_NAMES = {"tur": _("Türkçe"), "eng": _("İngilizce"), "deu": _("Almanca"), "fra": _("Fransızca"),
                  "spa": _("İspanyolca"), "ara": _("Arapça"), "rus": _("Rusça")}

    def build_options(self, f):
        self.langs = pdftools.ocr_languages()
        combos = {}
        if "tur" in self.langs and "eng" in self.langs:
            combos[_("Türkçe + İngilizce")] = "tur+eng"
        for l in self.langs:
            combos[self.LANG_NAMES.get(l, l)] = l
        self.combos = combos
        self.lang = tk.StringVar(value=next(iter(combos), ""))
        self.output = tk.StringVar(value="pdf")
        self.dpi = tk.StringVar(value="300")
        self.pages = tk.StringVar()

        r = _row(f, (0, 0))
        ttk.Label(r, text=_("Dil"), style="Section.TLabel").pack(side="left")
        ttk.Combobox(r, textvariable=self.lang, values=list(combos), state="readonly",
                     width=20).pack(side="left", padx=10)
        ttk.Label(r, text=_("Kalite (DPI)"), style="Section.TLabel").pack(side="left", padx=(14, 0))
        ttk.Combobox(r, textvariable=self.dpi, values=["200", "300", "400"], state="readonly",
                     width=6).pack(side="left", padx=10)
        ttk.Label(r, text=_("Sayfalar"), style="Section.TLabel").pack(side="left", padx=(14, 0))
        ttk.Entry(r, textvariable=self.pages, width=14).pack(side="left", padx=10)
        ttk.Label(r, text=_("Boş = hepsi"), style="Muted.TLabel").pack(side="left")
        r = _row(f)
        ttk.Label(r, text=_("Çıktı"), style="Section.TLabel").pack(side="left")
        for text, v in [(_("Aranabilir PDF"), "pdf"), (_("Word (.docx, sadece metin)"), "docx"),
                        (_("Metin (.txt)"), "txt")]:
            ttk.Radiobutton(r, text=text, value=v, variable=self.output).pack(side="left", padx=(12, 0))

    def after_restore(self):
        if self.lang.get() not in self.combos:
            self.lang.set(next(iter(self.combos), ""))

    def on_ready(self):
        if not self.combos:
            self.status.set(_("⚠ Tesseract bulunamadı. Kurulum: winget install UB-Mannheim.TesseractOCR"))
            self.run_btn.state(["disabled"])

    def validate(self):
        if not self.combos:
            return _("Tesseract OCR kurulu değil.\nKurmak için: winget install UB-Mannheim.TesseractOCR")

    def snapshot(self):
        return {"lang": self.combos[self.lang.get()], "dpi": int(self.dpi.get()),
                "output": self.output.get(), "pages": self.pages.get().strip()}

    def process(self, path, out_dir, ctx, pw, say):
        return [pdftools.ocr_pdf(path, out_dir, ctx["lang"], ctx["dpi"], ctx["output"], pw,
                                 ctx["pages"], say)]
