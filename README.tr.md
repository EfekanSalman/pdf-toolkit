# PDF Araçları

[English](README.md) | **Türkçe**

Windows için masaüstü PDF uygulaması. Çevrimdışı çalışır, dosyalarınız bilgisayarınızdan çıkmaz.

![PDF Araçları — birleştir](docs/screenshots/merge.png)

**Başlatma:** `PDFAraclari.pyw`'ye çift tıklayın (konsol penceresi açmaz) veya `python app.py`.
**Kurulum:** `python -m pip install -r requirements.txt`

Araçlar soldaki kenar çubuğunda gruplanır. **⚙ Ayarlar**'dan arayüz dilini (Türkçe / English), hangi araçların görüneceğini seçebilir,
seçimlerin (kalite, klasör, dil…) hatırlanmasını açıp kapatabilir, masaüstü / Başlat menüsü kısayolu ve
sağ tık menüsü ekleyip kaldırabilirsiniz.

Uzun işlemlerde (birleştirme, OCR, dönüştürme, toplu işler) **İptal** düğmesi çıkar; işi temiz biçimde durdurur, yarım dosya bırakmaz.

<img src="docs/screenshots/settings.png" alt="Ayarlar" width="420">

| Araç | Ne yapar |
|---|---|
| Birleştir | PDF'leri sürükle-bırak, sırala, sayfa seç, birleştir (yer imi opsiyonlu) |
| Böl | Her sayfa ayrı / her N sayfada bir / aralıklara göre / seçili sayfaları çıkar |
| Sayfalar | Küçük resimlerle sayfa seç, sürükleyerek sırala, döndür, sil, çoğalt, başka PDF'ten sayfa ekle, geri al |
| Sayfa düzeni | Bir kâğıda 2/4/6/8/9/16 sayfa, tüm sayfaları A4/A3/A5/Letter'a eşitle, kenar kırp (otomatik/mm), kitapçık |
| Yer imleri | İçindekiler ekle, düzenle, sırala, iç içe al; yazı boyutuna göre başlıkları otomatik bul |
| Dönüştür | PDF↔Word, Excel→PDF, PowerPoint→PDF, PDF→Resim, PDF→Metin, Resim→PDF, HEIC→JPG |
| İçerik çıkar | Gömülü resimler (orijinal kalitede), tablolar → Excel, PDF'e ekli dosyalar |
| OCR | Taranmış PDF → aranabilir PDF / Word / metin (Tesseract gerekir) |
| PDF sıkıştır | Hafif / Orta / Güçlü; sonucu ve kazancı gösterir |
| Resim küçült | PNG / JPG / WebP / AVIF / HEIC: kalite, en uzun kenar, **hedef boyut (MB)**, biçim değiştirme |
| Şifre | AES-256 şifre koy / şifreyi kaldır |
| Karart | TC kimlik no, IBAN, telefon, e-posta, kart no, yazdığınız kelimeler ve elle seçilen alanlar **kalıcı silinir** |
| Bilgi temizle | PDF: yazar, başlık, program, tarih, XMP. Fotoğraf: konum (GPS), kamera, tarih — kayıpsız |
| İmza | Resim seç ya da fareyle çiz, sayfada yerleştir (görsel imza, e-imza değildir) |
| Damga | Filigran ve sayfa numarası (Türkçe karakter destekli) |
| Form doldur | Doldurulabilir PDF formlarını doldur; istenirse sabitle (düzenlenemez yap) |
| Karşılaştır | İki sürümü kelime kelime karşılaştırır; yan yana renkli rapor PDF'i |
| Klasör izle | Bir klasöre atılan dosyaları uygulama açıkken otomatik sıkıştır / OCR'la / temizle / PDF'e çevir |

Çıktılar önce geçici dosyaya yazılır ve doğrulanır; var olan dosyanın üstüne yazılmaz.
Excel / PowerPoint / Word → PDF için Microsoft Office ya da LibreOffice gerekir.


## Ekran görüntüleri

| | |
|---|---|
| ![Sayfa düzenleyici: sırala, döndür, sil](docs/screenshots/editor.png) | ![Karart: TC no, IBAN, e-posta…](docs/screenshots/redact.png) |
| Sayfa düzenleyici: sırala, döndür, sil | Karart: TC no, IBAN, e-posta… |
| ![İki sürümü karşılaştır](docs/screenshots/compare.png) | ![Resim küçült (koyu tema)](docs/screenshots/image_dark.png) |
| İki sürümü karşılaştır | Resim küçült (koyu tema) |

## Sağ tık menüsü
**⚙ Ayarlar → Windows** bölümündeki düğme, PDF'lere sağ tıklayınca "PDF Araçları ile …" seçeneklerini ekler
(yalnızca sizin kullanıcı hesabınızda, yönetici izni gerekmez; aynı yerden kaldırılır).
Windows 11'de "Diğer seçenekleri göster" altında görünür. Birden çok PDF seçerseniz hepsi birlikte açılır.

## Komut satırı (toplu iş)
```
python cli.py merge a.pdf b.pdf -o birlesik.pdf
python cli.py compress *.pdf --level medium
python cli.py split rapor.pdf --mode ranges --value "1-3, 4-6"
python cli.py ocr tarama.pdf --lang tur+eng --output docx
python cli.py redact form.pdf --patterns tc,iban --terms "Ayşe Yılmaz"
python cli.py clean foto.jpg rapor.pdf
python cli.py compare eski.pdf yeni.pdf
python cli.py office tablo.xlsx sunum.pptx
python cli.py shell install   # / uninstall / status
```

## OCR için
`winget install UB-Mannheim.TesseractOCR` (Türkçe için kurulumda "Turkish" dil verisini seçin).

## Geliştirme

```
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
```

Testler kendi küçük PDF'lerini üretir; ayarlarınıza ya da kayıt defterine dokunmaz, ayrıca her arayüz metninin
İngilizcesi olup olmadığını da denetler. Her gönderimde GitHub üzerinde otomatik çalışır.

## Lisans
Copyright (C) 2026 Efekan Salman

Bu proje **GNU Affero Genel Kamu Lisansı v3.0 (AGPL-3.0-or-later)** ile lisanslanmıştır; tam metin [LICENSE](LICENSE) dosyasındadır.

- Herkes ücretsiz kullanabilir, inceleyebilir, değiştirebilir ve dağıtabilir; ticari kullanım da dahil.
- Programı (değiştirilmiş ya da değiştirilmemiş) dağıtan veya internet üzerinden hizmet olarak sunan herkes,
  **tüm kaynak kodunu aynı lisansla açmak** ve telif bildirimini korumak zorundadır.
- Kaynak kodunu açmadan (kapalı/ticari bir üründe) kullanmak isteyenler için ayrı bir ticari lisans mümkündür;
  bunun için proje sahibiyle GitHub üzerinden iletişime geçin.

**Üçüncü taraf kütüphaneler:** [PyMuPDF](https://pymupdf.readthedocs.io/) da AGPL-3.0 (ya da Artifex ticari lisansı)
ile lisanslıdır. Bu projenin ticari lisansı PyMuPDF'i kapsamaz; kapalı kullanımda PyMuPDF için Artifex'ten ayrıca
lisans alınması gerekir. Diğer bağımlılıklar (pypdf, Pillow, pdf2docx, openpyxl, tkinterdnd2, sv_ttk vb.) MIT/BSD
gibi serbest lisanslıdır.
