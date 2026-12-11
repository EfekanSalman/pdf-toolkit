# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Windows Gezgini sağ tık menüsü (yalnızca bu kullanıcı için, HKCU) ve çoklu seçim toplayıcı.

Gezgin, birden çok dosya seçilince her dosya için ayrı süreç başlatır. collect() bunları
~1 sn içinde tek listede toplar; ilk gelen süreç "lider" olur ve arayüzü açar.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
import uuid
from pathlib import Path

from i18n import _

ROOT = Path(__file__).resolve().parent
LAUNCHER = ROOT / "PDFAraclari.pyw"
BASE = r"Software\Classes\SystemFileAssociations\.pdf\shell"
PREFIX = "PDFAraclari_"
VERBS = [
    ("merge", _("PDF Araçları ile birleştir")),
    ("convert", _("PDF Araçları ile dönüştür")),
    ("compress", _("PDF Araçları ile sıkıştır")),
    ("split", _("PDF Araçları ile böl")),
    ("editor", _("PDF Araçları ile sayfaları düzenle")),
    ("redact", _("PDF Araçları ile karart (sansür)")),
    ("privacy", _("PDF Araçları ile gizli bilgileri temizle")),
]
ICON = ROOT / "app.ico"
SHORTCUT_NAME = _("PDF Araçları") + ".lnk"


# ----------------------------------------------------------- simge ve kısayollar
def app_icon() -> str:
    """Uygulama simgesi (.ico); yoksa çizip oluşturur."""
    if not ICON.exists():
        from PIL import Image, ImageDraw, ImageFont

        S = 256
        im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((20, 8, 236, 248), radius=36, fill=(220, 38, 38))
        d.polygon([(176, 8), (236, 68), (176, 68)], fill=(255, 160, 160))
        try:
            font = ImageFont.truetype("seguisb.ttf", 84)
        except OSError:
            font = ImageFont.load_default()
        d.text((128, 160), "PDF", fill="white", font=font, anchor="mm")
        im.save(ICON, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return str(ICON)


def _shell_folder(where: str) -> Path:
    import win32com.client

    name = {"desktop": "Desktop", "start": "Programs"}[where]
    return Path(win32com.client.Dispatch("WScript.Shell").SpecialFolders(name))


def shortcut_path(where: str) -> Path:
    return _shell_folder(where) / SHORTCUT_NAME


ALL_SHORTCUT_NAMES = ("PDF Araçları.lnk", "PDF Toolkit.lnk")  # dil değişse de eski kısayol bulunur


def _existing_shortcuts(where: str) -> list[Path]:
    folder = _shell_folder(where)
    return [folder / n for n in ALL_SHORTCUT_NAMES if (folder / n).exists()]


def has_shortcut(where: str) -> bool:
    try:
        return bool(_existing_shortcuts(where))
    except Exception:
        return False


def make_shortcut(where: str) -> str:
    """where: 'desktop' | 'start'. Konsol açmayan başlatıcıya kısayol oluşturur."""
    import win32com.client

    path = shortcut_path(where)
    # WScript, adı ANSI'ye çevirip 'ı' harfini bozuyor: ASCII adla kaydedip yeniden adlandır.
    tmp = path.with_name("PDFAraclari_kisayol.lnk")
    sc = win32com.client.Dispatch("WScript.Shell").CreateShortCut(str(tmp))
    sc.TargetPath = gui_python()
    sc.Arguments = f'"{LAUNCHER}"'
    sc.WorkingDirectory = str(ROOT)
    sc.IconLocation = app_icon()
    sc.Description = "PDF Araclari"
    sc.save()
    os.replace(tmp, path)
    return str(path)


def remove_shortcut(where: str) -> bool:
    found = _existing_shortcuts(where)
    for p in found:
        p.unlink()
    return bool(found)


def gui_python() -> str:
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    return str(w if w.exists() else exe)


def command_for(tab: str) -> str:
    return f'"{gui_python()}" "{LAUNCHER}" --ctx --tab {tab} "%1"'


def install(base: str = BASE) -> list[str]:
    import winreg

    made = []
    for tab, label in VERBS:
        path = f"{base}\\{PREFIX}{tab}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as k:
            winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, label)
            try:
                icon = app_icon()
            except Exception:
                icon = gui_python()
            winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, icon)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path + r"\command") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, command_for(tab))
        made.append(path)
    return made


def uninstall(base: str = BASE) -> int:
    import winreg

    removed = 0
    for tab, _label in VERBS:
        path = f"{base}\\{PREFIX}{tab}"
        for sub in (path + r"\command", path):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
                removed += sub == path
            except FileNotFoundError:
                pass
    return removed


def is_installed(base: str = BASE) -> bool:
    import winreg

    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{base}\\{PREFIX}merge"))
        return True
    except FileNotFoundError:
        return False


def _natural(p: str):
    import re
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", Path(p).name)]


def collect(tab: str, path: str, wait: float = 1.0) -> list[str] | None:
    """Aynı sekme için eşzamanlı başlayan süreçlerin dosyalarını toplar.

    Lider süreç dosya listesini, diğerleri None döner (hemen çıkmalı).
    """
    q = Path(tempfile.gettempdir()) / "PDFAraclari_ctx"
    q.mkdir(exist_ok=True)
    (q / f"{tab}_{uuid.uuid4().hex}.txt").write_text(path, encoding="utf-8")
    lock = q / f"{tab}.lock"
    try:
        lock.mkdir()
    except FileExistsError:
        try:
            if time.time() - lock.stat().st_mtime > 20:  # çökmüş lider kalıntısı
                shutil.rmtree(lock, ignore_errors=True)
                lock.mkdir()
            else:
                return None
        except OSError:
            return None
    try:
        found: dict[str, str] = {}
        quiet_until = time.time() + wait
        while time.time() < quiet_until:
            for f in q.glob(f"{tab}_*.txt"):
                try:
                    found[f.name] = f.read_text(encoding="utf-8").strip()
                    f.unlink()
                    quiet_until = max(quiet_until, time.time() + 0.35)  # yeni gelen: biraz daha bekle
                except OSError:
                    pass
            time.sleep(0.08)
        return sorted(dict.fromkeys(found.values()), key=_natural)
    finally:
        shutil.rmtree(lock, ignore_errors=True)
