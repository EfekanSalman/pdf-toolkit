# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""errors.py ve açma/yazma hata mesajlarının çevirileri."""
EN = {
    "'{name}' eklenemedi: {why}": "'{name}' could not be added: {why}",
    "dosya bozuk ya da geçerli bir PDF değil.": "the file is damaged or not a valid PDF.",
    "bellek yetersiz. Dosyayı daha küçük parçalara bölüp tekrar deneyin.":
        "out of memory. Split the file into smaller parts and try again.",
    "dosya ya da klasör bulunamadı (taşınmış ya da silinmiş olabilir).":
        "file or folder not found (it may have been moved or deleted).",
    "yazma/okuma izni yok ya da dosya başka bir programda açık.":
        "no permission, or the file is open in another program.",
    "diskte yeterli boş yer yok.": "not enough free disk space.",
    "dosyaya erişilemedi ({msg}).": "the file could not be accessed ({msg}).",
    "beklenmeyen hata ({kind}: {msg}).": "unexpected error ({kind}: {msg}).",

    "Parola yanlış. '{name}' için şifreyi tekrar girin:": "Wrong password. Enter the password for '{name}' again:",
    "'{name}' için parola yanlış.": "Wrong password for '{name}'.",
    "'{name}' şifreli: parola gerekli.": "'{name}' is password-protected: a password is required.",
    "'{name}' bulunamadı (taşınmış ya da silinmiş olabilir).": "'{name}' was not found (it may have been moved or deleted).",
    "Kayıt klasörü bulunamadı: {dir}": "Output folder not found: {dir}",
    "'{dir}' klasörüne yazılamadı: {why}": "Could not write to '{dir}': {why}",
}
