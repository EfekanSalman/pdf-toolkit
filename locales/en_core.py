# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Çekirdek modüllerin (merger, converter, pdftools, imagetools, extra_tools) İngilizce çevirileri."""

EN = {
    # ---------------------------------------------------------------- merger
    "Sayfa seçimi boş.": "Page selection is empty.",
    "Önce PDF ekleyin.": "Add PDFs first.",
    "Çıktı dosyası, birleştirilen dosyalardan biriyle aynı olamaz.":
        "The output file can't be one of the files being merged.",
    "Şifre gerekli: {path}": "Password required: {path}",
    "'{name}' açılamadı: {e}": "Couldn't open '{name}': {e}",
    "'{tok}' geçersiz: bu dosyada 1-{total} arası sayfa var.":
        "'{tok}' is invalid: this file has pages 1-{total}.",
    "Doğrulama başarısız: beklenen {expected} sayfa, yazılan {written}.":
        "Verification failed: expected {expected} pages, wrote {written}.",
    "Geçersiz sayfa ifadesi: '{tok}'": "Invalid page expression: '{tok}'",
    "'{name}' eklenemedi: {e}": "Couldn't add '{name}': {e}",

    # ---------------------------------------------------------------- converter
    "Resim yok.": "No images.",
    "HEIC desteği için: python -m pip install pillow-heif":
        "For HEIC support: python -m pip install pillow-heif",
    "Çıktı boş üretildi.": "The output was empty.",
    "Microsoft Office ya da LibreOffice gerekli.": "Microsoft Office or LibreOffice is required.",
    "Office PDF üretemedi.": "Office couldn't produce a PDF.",
    "{stem}_sayfa{num}": "{stem}_page{num}",
    "'{name}' içinde metin yok (taranmış/resim PDF olabilir; OCR gerekir).":
        "'{name}' contains no text (it may be a scanned/image PDF; OCR is needed).",
    "Desteklenmeyen dosya: {name}": "Unsupported file: {name}",
    "_sayfalar": "_pages",
    "{app} → PDF çevrilemedi: {err}": "{app} → PDF conversion failed: {err}",
    "'{name}' Word'e çevrilemedi: {e}": "Couldn't convert '{name}' to Word: {e}",
    "--- Sayfa {n} ---": "--- Page {n} ---",
    "Word PDF üretemedi.": "Word couldn't produce a PDF.",
    "LibreOffice çeviremedi: {err}": "LibreOffice conversion failed: {err}",
    "Word → PDF çevrilemedi (Microsoft Word veya LibreOffice kurulu olmalı). {err}":
        "Word → PDF conversion failed (Microsoft Word or LibreOffice must be installed). {err}",

    # ---------------------------------------------------------------- pdftools
    "Gri": "Gray",
    "Siyah": "Black",
    "Kırmızı": "Red",
    "Mavi": "Blue",
    "Yeşil": "Green",
    "Alt orta": "Bottom center",
    "Alt sağ": "Bottom right",
    "Alt sol": "Bottom left",
    "Üst orta": "Top center",
    "Üst sağ": "Top right",
    "Üst sol": "Top left",
    "sayfa{n}": "page{n}",
    "sayfalar_{list}": "pages_{list}",
    "secilen": "selected",
    "_bolunmus": "_split",
    "_sifreli": "_protected",
    "_sifresiz": "_unlocked",
    "_kucuk": "_small",
    "_damgali": "_stamped",
    "_imzali": "_signed",
    "Şifre boş olamaz.": "Password can't be empty.",
    "Filigran ya da sayfa numarasından en az birini seçin.":
        "Choose at least one: watermark or page numbers.",
    "Türkçe karakter destekli bir yazı tipi bulunamadı (arial.ttf).":
        "No suitable Unicode font found (arial.ttf).",
    "Tesseract dil verisi bulunamadı. Kurulum: winget install UB-Mannheim.TesseractOCR":
        "Tesseract language data not found. Install: winget install UB-Mannheim.TesseractOCR",
    "İmza görseli yok.": "No signature image.",
    "Sayfalarda okunabilir metin bulunamadı.": "No readable text found on the pages.",
    "N en az 1 olmalı.": "N must be at least 1.",
    "'{name}' zaten şifresiz.": "'{name}' is not password-protected.",
    "Dil verisi yok: {langs}": "Missing language data: {langs}",
    "'Her N sayfada bir' için N bir sayı olmalı.": "For 'Every N pages', N must be a number.",
    "Aralıkları yazın (örn: 1-3, 4-6, 9).": "Enter the ranges (e.g. 1-3, 4-6, 9).",
    "{name}: parça {i}/{n}": "{name}: part {i}/{n}",
    "Çıkarılacak sayfaları yazın (örn: 2, 5-7).": "Enter the pages to extract (e.g. 2, 5-7).",
    "{name}: OCR sayfa {i}/{n}": "{name}: OCR page {i}/{n}",
    "Bilinmeyen bölme türü: {mode}": "Unknown split mode: {mode}",

    # ---------------------------------------------------------------- imagetools
    "zaten küçük/optimize": "already small/optimized",
    "hedef boyuta ulaşılamadı": "target size not reached",
    "Bilinmeyen biçim: {fmt}": "Unknown format: {fmt}",
    "PNG hedefe sığmadığı için WebP'ye çevrildi": "converted to WebP because PNG didn't fit the target",
    "hedef için küçültüldü": "downscaled to fit the target",
    "'{name}' animasyonlu GIF; desteklenmiyor.": "'{name}' is an animated GIF; not supported.",

    # ---------------------------------------------------------------- extra_tools
    "Başlık": "Title",
    "Yazar": "Author",
    "Konu": "Subject",
    "Anahtar kelimeler": "Keywords",
    "Oluşturan program": "Creator app",
    "Üretici": "Producer",
    "Oluşturma tarihi": "Created",
    "Değiştirme tarihi": "Modified",
    "TC kimlik no": "Turkish ID no",
    "Telefon": "Phone",
    "E-posta": "E-mail",
    "Kart no": "Card no",
    "Kelime": "Word",
    "Elle seçilen alan": "Manual area",
    "temiz": "clean",
    "📍 konum": "📍 location",
    "kamera": "camera",
    "tarih": "date",
    "XMP": "XMP",
    "metin": "text",
    "EXIF": "EXIF",
    "{n} ekli dosya": "{n} attached file(s)",
    "Karartılacak bir şey seçilmedi (kelime, kalıp ya da alan).":
        "Nothing selected to redact (word, pattern or area).",
    "{name}: sayfa {i}/{n} taranıyor": "{name}: scanning page {i}/{n}",
    "'{term}' sayfa {page}'de silinemedi; dosya kaydedilmedi.":
        "'{term}' couldn't be removed on page {page}; file not saved.",
    "Geçerli bir JPEG değil.": "Not a valid JPEG.",
    "Geçerli bir PNG değil.": "Not a valid PNG.",
    "Geçerli bir WebP değil.": "Not a valid WebP.",
    "JPEG yapısı okunamadı.": "Couldn't read the JPEG structure.",
    "WebP'de konum ayrı silinemediği için tüm EXIF silindi":
        "all EXIF removed, since location can't be removed separately in WebP",
    "{ext} biçiminde bilgi silme desteklenmiyor. Resim sekmesinden JPG/WebP'ye çevirirseniz bilgiler zaten silinir.":
        "Removing metadata isn't supported for {ext}. Converting to JPG/WebP in the Image tab removes it anyway.",
    "Konum bilgisi silinemedi.": "Couldn't remove the location data.",
    "Temizlenen resim doğrulanamadı: {e}": "Couldn't verify the cleaned image: {e}",
    "Sayfa sayısı 2, 4, 6, 8, 9 ya da 16 olmalı.": "Pages per sheet must be 2, 4, 6, 8, 9 or 16.",
    "_{n}li": "_{n}up",
    "Sayfalar boş görünüyor, kırpılacak içerik bulunamadı.": "Pages look empty; no content to crop to.",
    "Kırpma payları sayfadan büyük.": "Crop margins are larger than the page.",
    "_karartilmis": "_redacted",
    "_temiz": "_clean",
    "_kirpilmis": "_cropped",
    "_kitapcik": "_booklet",
    "_doldurulmus": "_filled",
    "_yerimli": "_bookmarked",
    "_tablolar": "_tables",
    "_ekler": "_attachments",
    "_resimler": "_images",
    "ek": "attachment",
    "Metin okunuyor…": "Reading text…",
    "İki dosyada da metin yok (taranmış olabilir; önce OCR uygulayın).":
        "Neither file contains text (they may be scanned; run OCR first).",
    "Karşılaştırılıyor ({a} / {b} kelime)…": "Comparing ({a} / {b} words)…",
    "Silindi": "Deleted",
    "Eklendi": "Added",
    "Değişti": "Changed",
    "Sayfa {page} — {kind}: ": "Page {page} — {kind}: ",
    "ESKİ: ": "OLD: ",
    "YENİ: ": "NEW: ",
    "{label}  •  sayfa {n}": "{label}  •  page {n}",
    "(bu sayfa yok)": "(no such page)",
    "{old}_vs_{new}_karsilastirma": "{old}_vs_{new}_comparison",
    "sayfa{page}_resim{num}": "page{page}_image{num}",
    "{name}: {n} resim çıkarıldı": "{name}: {n} images extracted",
    "'{name}' içinde (en az {px}px) gömülü resim yok.":
        "'{name}' has no embedded images (at least {px}px).",
    "{name}: tablo aranıyor, sayfa {n}": "{name}: looking for tables, page {n}",
    "'{name}' içinde tablo bulunamadı (taranmış PDF'lerde önce OCR gerekir).":
        "No tables found in '{name}' (scanned PDFs need OCR first).",
    "'{name}' içinde ekli dosya yok.": "'{name}' has no attached files.",
    "Metin yok; başlık bulunamadı (taranmış PDF'te önce OCR).":
        "No text; no headings found (run OCR first on scanned PDFs).",
    "Belirgin başlık bulunamadı (tüm yazılar aynı boyutta).":
        "No distinct headings found (all text is the same size).",
    "(başlıksız)": "(untitled)",
    "S{page}_T{n}": "P{page}_T{n}",
}
