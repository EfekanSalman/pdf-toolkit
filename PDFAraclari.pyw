# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""PDF Araçları başlatıcısı: çift tıklayınca konsol penceresi olmadan açılır."""
import os
import sys
import traceback
from pathlib import Path

# pythonw'da stdout/stderr yoktur; yazmaya çalışan kütüphaneler (tqdm, logging) çökmesin.
for _name in ("stdout", "stderr"):
    if getattr(sys, _name) is None:
        setattr(sys, _name, open(os.devnull, "w"))

sys.path.insert(0, str(Path(__file__).resolve().parent))



def main():
    try:
        import app

        app.run(sys.argv[1:])
    except Exception:
        try:
            import tkinter as tk
            from tkinter import messagebox

            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("PDF Araçları açılamadı / PDF Toolkit could not start", traceback.format_exc()[-1800:])
        except Exception:
            pass


# Koruma şart: sayfa işleri için açılan yardımcı süreçler bu dosyayı içe aktarır,
# uygulamanın ikinci kez açılmasını bu koşul engeller.
if __name__ == "__main__":
    main()
