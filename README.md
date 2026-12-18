# PDF Toolkit (PDF Araçları)

**English** | [Türkçe](README.tr.md)

A desktop PDF toolkit for Windows. It works fully offline — your files never leave your computer.

![PDF Toolkit — merge](docs/screenshots/en/merge.png)

> The interface is available in **English** and **Turkish**. On first start it follows your Windows language;
> change it any time in **⚙ Settings → Dil / Language**. (Turkish UI names are shown in parentheses below.)

**Run:** double-click `PDFAraclari.pyw` (no console window) or `python app.py`.
**Install:** `python -m pip install -r requirements.txt` (Python 3.10+)

Tools are grouped in the left sidebar. In **⚙ Settings** you can pick the language, choose which tools are shown,
turn on/off remembering your choices (quality, folders, language…), and add or remove desktop / Start menu
shortcuts and the Explorer right-click menu.

Long jobs (merge, OCR, conversions, batch runs) show a **Cancel** button that stops them cleanly and leaves no half-written files.

<img src="docs/screenshots/en/settings.png" alt="Settings" width="420">

| Tool (UI name) | What it does |
|---|---|
| Merge (Birleştir) | Drag & drop PDFs, reorder, pick page ranges, merge (optional bookmark per file) |
| Split (Böl) | Every page separately / every N pages / by ranges / extract selected pages |
| Pages (Sayfalar) | Thumbnail editor: select, drag to reorder, rotate, delete, duplicate, insert pages from another PDF, undo |
| Page layout (Sayfa düzeni) | 2/4/6/8/9/16 pages per sheet, resize all pages to A4/A3/A5/Letter, crop margins (auto or mm), booklet |
| Bookmarks (Yer imleri) | Add, edit, reorder and nest the table of contents; auto-detect headings by font size |
| Convert (Dönüştür) | PDF↔Word, Excel→PDF, PowerPoint→PDF, PDF→Image, PDF→Text, Image→PDF, HEIC→JPG |
| Extract (İçerik çıkar) | Embedded images (original quality), tables → Excel, file attachments |
| OCR | Scanned PDF → searchable PDF / Word / text (requires Tesseract) |
| Compress PDF (PDF sıkıştır) | Light / Medium / Strong; shows the size saved |
| Shrink images (Resim küçült) | PNG / JPG / WebP / AVIF / HEIC: quality, max side, **target size (MB)**, format conversion |
| Password (Şifre) | Add AES-256 password / remove password |
| Redact (Karart) | Turkish ID numbers, IBANs, phone numbers, e-mails, card numbers, your own words and hand-drawn areas are **permanently removed** |
| Clean metadata (Bilgi temizle) | PDF: author, title, producer, dates, XMP. Photos: location (GPS), camera, date — lossless |
| Signature (İmza) | Pick an image or draw with the mouse, place it on the page (visual signature, not a certified e-signature) |
| Stamp (Damga) | Watermark and page numbers (Unicode / Turkish characters supported) |
| Fill forms (Form doldur) | Fill fillable PDF forms; optionally flatten them (make non-editable) |
| Compare (Karşılaştır) | Word-by-word comparison of two versions; side-by-side color-coded report PDF |
| Watch folder (Klasör izle) | While the app is open, files dropped into a folder are automatically compressed / OCR'd / cleaned / converted to PDF |

Output is first written to a temporary file and verified; existing files are never overwritten.
Excel / PowerPoint / Word → PDF requires Microsoft Office or LibreOffice.


## Screenshots

| | |
|---|---|
| ![Page editor: reorder, rotate, delete](docs/screenshots/en/editor.png) | ![Redact: ID numbers, IBANs, e-mails…](docs/screenshots/en/redact.png) |
| Page editor: reorder, rotate, delete | Redact: ID numbers, IBANs, e-mails… |
| ![Compare two versions](docs/screenshots/en/compare.png) | ![Shrink images (dark theme)](docs/screenshots/en/image_dark.png) |
| Compare two versions | Shrink images (dark theme) |

## Right-click menu
The button under **⚙ Settings → Windows** adds "… with PDF Toolkit" entries to the right-click menu of PDF files
(for your user account only, no admin rights needed; removed from the same place).
On Windows 11 they appear under "Show more options". If you select several PDFs, they all open together.

## Command line (batch jobs)
```
python cli.py merge a.pdf b.pdf -o merged.pdf
python cli.py compress *.pdf --level medium
python cli.py split report.pdf --mode ranges --value "1-3, 4-6"
python cli.py ocr scan.pdf --lang tur+eng --output docx
python cli.py redact form.pdf --patterns tc,iban,phone,email,card --terms "Jane Doe"
python cli.py clean photo.jpg report.pdf
python cli.py compare old.pdf new.pdf
python cli.py office sheet.xlsx slides.pptx
python cli.py shell install   # / uninstall / status
```

## OCR
`winget install UB-Mannheim.TesseractOCR` (select the language data you need during setup, e.g. "Turkish").

## Development

```
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
```

The tests build their own small PDFs, never touch your settings or the registry, and also check that every
interface string has an English translation. They run automatically on GitHub for every push.

## License
Copyright (C) 2026 Efekan Salman

This project is licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0-or-later)**;
see the [LICENSE](LICENSE) file for the full text.

- Anyone may use, study, modify and distribute it free of charge, including for commercial purposes.
- Anyone who distributes the program (modified or not) or offers it as a network service must
  **release the complete source code under the same license** and keep the copyright notice.
- If you want to use it without releasing your source code (e.g. in a closed/commercial product), a separate
  commercial license is available — contact the author via GitHub.

**Third-party libraries:** [PyMuPDF](https://pymupdf.readthedocs.io/) is also licensed under AGPL-3.0 (or an Artifex
commercial license). This project's commercial license does not cover PyMuPDF; closed-source use requires a separate
license from Artifex. Other dependencies (pypdf, Pillow, pdf2docx, openpyxl, tkinterdnd2, sv_ttk, etc.) use permissive
licenses such as MIT/BSD.
