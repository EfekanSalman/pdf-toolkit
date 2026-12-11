# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Arayüz dili (Türkçe / English).

Kaynak metinler Türkçedir; `_("Türkçe metin")` İngilizce seçiliyse çevirisini döner.
Çeviriler locales/en_*.py dosyalarındaki `EN = {"Türkçe": "English"}` sözlüklerindedir.
Değişkenli metinler: `_("{n} dosya").format(n=3)` (yer tutucu adları çeviride aynen kalır).

Dil, modüller içe aktarılırken (sabitler dahil) belirlenir; değişiklik yeniden başlatınca uygulanır.
"""
from __future__ import annotations

import importlib
import json
import os
import pkgutil
from pathlib import Path

SETTINGS = Path(os.environ.get("APPDATA", Path.home())) / "PDFAraclari" / "settings.json"
LANGUAGES = {"tr": "Türkçe", "en": "English"}


def _detect() -> str:
    try:
        d = json.loads(SETTINGS.read_text(encoding="utf-8"))
        if d.get("language") in LANGUAGES:
            return d["language"]
        return "tr"  # dil seçeneğinden önceki kullanıcılar: Türkçe devam
    except (OSError, ValueError):
        pass
    try:  # ilk açılış: Windows dili Türkçe ise Türkçe, değilse İngilizce
        import ctypes

        return "tr" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x1F else "en"
    except Exception:
        return "tr"


LANG: str = os.environ.get("PDFARACLARI_LANG") or _detect()
_EN: dict | None = None


def _table() -> dict:
    global _EN
    if _EN is None:
        _EN = {}
        import locales

        for m in pkgutil.iter_modules(locales.__path__):
            if m.name.startswith("en_"):
                _EN.update(getattr(importlib.import_module(f"locales.{m.name}"), "EN", {}))
    return _EN


def _(s: str) -> str:
    if LANG == "tr" or not s:
        return s
    return _table().get(s, s)


def missing(strings) -> list[str]:
    """Çevirisi olmayan metinler (test için)."""
    t = _table()
    return [s for s in strings if s not in t]
