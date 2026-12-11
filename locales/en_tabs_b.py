# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""English UI strings for more_tabs.py and editor_tab.py."""

EN = {
    # ---- shared helpers (more_tabs.py) ----
    "Şifreli PDF": "Encrypted PDF",
    "'{name}' için şifre:": "Password for '{name}':",
    "Hata": "Error",
    "Eksik": "Missing",
    "Bitti": "Done",
    "Dosya seç": "Choose files",
    "Kaydet": "Save",
    "Sayfa": "Pages",
    "Sayfa {n}": "Page {n}",
    "{n} sayfa": "{n} pages",
    "{name}  •  {n} sayfa": "{name}  •  {n} pages",
    "Kaydedildi: {name}": "Saved: {name}",
    "Kaydedilemedi": "Could not save",
    "PDF'i buraya sürükleyin (veya tıklayıp seçin)": "Drag a PDF here (or click to choose)",
    "✕ Sil": "✕ Delete",

    # ---- Compare ----
    "İki PDF seçin; kelime kelime karşılaştırılır.": "Choose two PDFs; they are compared word by word.",
    "ESKİ sürüm": "OLD version",
    "YENİ sürüm": "NEW version",
    "{title} PDF'ini buraya sürükleyin\n(veya tıklayıp seçin)": "Drag the {title} PDF here\n(or click to choose)",
    "Seçilmedi": "Not selected",
    "Raporu aç": "Open report",
    "⇄ Yer değiştir": "⇄ Swap",
    "Karşılaştır": "Compare",
    "Değişiklikler": "Changes",
    "Rapor PDF'inde eski sayfa solda (silinenler kırmızı), yeni sayfa sağda "
    "(eklenenler yeşil) yan yana gösterilir. Taranmış PDF'lerde önce OCR uygulayın.":
        "The report PDF shows the old page on the left (deletions in red) and the new page on the right "
        "(insertions in green), side by side. For scanned PDFs, run OCR first.",
    "Eski ve yeni PDF'i seçin.": "Choose the old and the new PDF.",
    "Karşılaştırılıyor…": "Comparing…",
    "Karşılaştırılamadı": "Comparison failed",
    "Fark yok: iki belgenin metni aynı.": "No differences: both documents have the same text.",
    "Metin farkı bulunamadı. (Yalnızca resim/biçim farkları algılanmaz.)":
        "No text differences found. (Image/formatting-only changes are not detected.)",
    "{n} değişiklik  •  {deleted} kelime silindi, {inserted} eklendi":
        "{n} changes  •  {deleted} words deleted, {inserted} inserted",
    "… ve {n} değişiklik daha (rapora bakın)": "… and {n} more changes (see the report)",

    # ---- Fill forms ----
    "Doldurulabilir PDF formunu buraya sürükleyin\n(veya tıklayıp seçin)":
        "Drag a fillable PDF form here\n(or click to choose)",
    "Formu sabitle (artık düzenlenemez, her programda aynı görünür)":
        "Flatten form (no longer editable, looks the same in every app)",
    "Alanları boşalt": "Clear fields",
    "Bir PDF formu seçin. Doldurulabilir alanlar burada listelenir.":
        "Choose a PDF form. Its fillable fields are listed here.",
    "{name}  •  {n} sayfa  •  {fields} alan": "{name}  •  {n} pages  •  {fields} fields",
    "Bu PDF'te doldurulabilir alan yok. (Düz bir PDF'e yazı eklemek için Damga ya da "
    "İmza aracını kullanabilirsiniz.)":
        "This PDF has no fillable fields. (To add text to a plain PDF, use the Stamp or "
        "Signature tool.)",
    "Önce bir PDF formu seçin.": "Choose a PDF form first.",
    "Alan yok": "No fields",
    "Bu PDF'te doldurulabilir alan yok.": "This PDF has no fillable fields.",
    "Kaydediliyor…": "Saving…",
    "Form kaydedildi.\n\n{path}\n\nKlasörde göstereyim mi?": "Form saved.\n\n{path}\n\nShow in folder?",

    # ---- Bookmarks ----
    "Başlık": "Title",
    "＋ Başlık ekle": "＋ Add heading",
    "＋ Alt başlık": "＋ Subheading",
    "▲ Yukarı": "▲ Up",
    "▼ Aşağı": "▼ Down",
    "→ İçeri al": "→ Indent",
    "← Dışarı al": "← Outdent",
    "Tümünü sil": "Delete all",
    "✨ Otomatik bul": "✨ Auto-detect",
    "Yazı boyutuna göre\nbaşlıkları bulur": "Finds headings\nby font size",
    "Değiştir": "Apply",
    "Yer imleri, PDF okuyucuda kenar çubuğunda içindekiler olarak görünür.":
        "Bookmarks appear as a table of contents in the PDF reader's sidebar.",
    "{name}  •  {n} sayfa  •  {marks} yer imi": "{name}  •  {n} pages  •  {marks} bookmarks",
    "Önce bir PDF seçin.": "Choose a PDF first.",
    "Yeni yer imi": "New bookmark",
    "Başlık:": "Title:",
    "Tüm yer imleri silinsin mi? (Kaydedene kadar dosya değişmez.)":
        "Delete all bookmarks? (The file is not changed until you save.)",
    "Otomatik bul": "Auto-detect",
    "Mevcut liste, bulunan başlıklarla değiştirilsin mi?": "Replace the current list with the detected headings?",
    "Başlıklar aranıyor…": "Looking for headings…",
    "Bulunamadı": "Not found",
    "{n} başlık bulundu. Kontrol edip gerekirse düzenleyin, sonra Kaydet.":
        "{n} headings found. Review and edit if needed, then Save.",
    "Yer imleri kaydedildi.\n\n{path}\n\nKlasörde göstereyim mi?": "Bookmarks saved.\n\n{path}\n\nShow in folder?",

    # ---- Watch folder ----
    "PDF'leri sıkıştır (orta)": "Compress PDFs (medium)",
    "Taranmış PDF'leri OCR'la (aranabilir PDF)": "OCR scanned PDFs (searchable PDF)",
    "Resimleri küçült (WebP)": "Shrink images (WebP)",
    "Gizli bilgileri temizle (PDF + fotoğraf)": "Clean hidden metadata (PDF + photos)",
    "Word / Excel / PowerPoint → PDF": "Word / Excel / PowerPoint → PDF",
    "Resimleri PDF'e çevir (her biri ayrı)": "Convert images to PDF (one each)",
    "Durdu": "Stopped",
    "Bir klasöre bıraktığınız dosyalar, uygulama açık olduğu sürece kendiliğinden işlenir.":
        "Files you drop into a folder are processed automatically while the app is open.",
    "İzlenecek klasör": "Folder to watch",
    "Klasörü seç…": "Choose folder…",
    "Çıktı klasörü": "Output folder",
    "Seç…": "Browse…",
    "Boş bırakırsanız '{folder}' alt klasörüne kaydedilir.": "If left empty, saves to the '{folder}' subfolder.",
    "islenenler": "processed",
    "Yapılacak iş": "Action",
    "Klasörde zaten olan dosyaları da işle": "Also process files already in the folder",
    "Uygulama açılınca izlemeyi kendiliğinden başlat": "Start watching automatically when the app opens",
    "İzlemeyi başlat": "Start watching",
    "Çıktı klasörünü aç": "Open output folder",
    "Kayıt": "Log",
    "Klasör seç": "Select folder",
    "Klasör yok": "No folder",
    "İzlenecek klasörü seçin.": "Choose the folder to watch.",
    "Çıktı klasörü oluşturulamadı: {error}": "Could not create output folder: {error}",
    "Durdur": "Stop",
    "İzleniyor: {folder}": "Watching: {folder}",
    "Başladı — {action}": "Started — {action}",
    "Durduruldu": "Stopped",
    "Klasör okunamadı: {error}": "Could not read folder: {error}",
    "değişiklik gerekmedi": "no changes needed",

    # ---- Page editor (editor_tab.py) ----
    "⟲ Sola döndür": "⟲ Rotate left",
    "⟳ Sağa döndür": "⟳ Rotate right",
    "⧉ Çoğalt": "⧉ Duplicate",
    "◀ Sola taşı": "◀ Move left",
    "Sağa taşı ▶": "Move right ▶",
    "↶ Geri al": "↶ Undo",
    "＋ PDF'ten sayfa ekle": "＋ Add pages from PDF",
    "Bir PDF açın. Sayfalara tıklayarak seçin, sürükleyerek sıralayın.":
        "Open a PDF. Click pages to select them, drag to reorder.",
    "PDF aç": "Open PDF",
    "Eklenecek PDF'ler": "PDFs to add",
    "Kaydedilmemiş değişiklik": "Unsaved changes",
    "Açık PDF'teki değişiklikler kaydedilmedi. Yine de yeni PDF açılsın mı?":
        "Changes to the open PDF have not been saved. Open the new PDF anyway?",
    "{n} sayfa  •  {sel} seçili": "{n} pages  •  {sel} selected",
    "  •  kaydedilmedi": "  •  unsaved",
    "Önce sayfa seçin (tıklayın; Ctrl/Shift ile çoklu).": "Select pages first (click; Ctrl/Shift for multiple).",
    "Kaydedilecek sayfa yok.": "There are no pages to save.",
    "Düzenlenmiş PDF'i kaydet": "Save edited PDF",
    "_duzenlendi": "_edited",
    "Açık olan PDF'in üstüne yazılamaz. Farklı bir ad seçin.": "Cannot overwrite an open PDF. Choose a different name.",
    "Doğrulama başarısız: sayfa sayısı tutmuyor.": "Verification failed: page count does not match.",
    "{n} sayfa kaydedildi.\n\n{path}\n\nKlasörde göstereyim mi?": "{n} pages saved.\n\n{path}\n\nShow in folder?",
    "Sayfa no": "Page",
}
