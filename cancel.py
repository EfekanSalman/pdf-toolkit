# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""İş parçacığında çalışan uzun işlemleri güvenle durdurma.

Mantık: arayüz bir `Token` üretir, iş parçacığı onu `bind` eder. Çekirdek işlevler uzun
döngülerinde (sayfa, dosya, parça) `checkpoint()` çağırır; iptal istendiyse `Cancelled`
fırlatılır. Hiçbir işlev değişkeni/imzası değişmez; token iş parçacığına bağlıdır.

Yazılan dosyalar zaten geçici dosya + os.replace ile kaydedildiği için iptalde yarım
dosya kalmaz; birden çok çıktı üreten işlevler iptalde kendi ürettiklerini siler.
"""
from __future__ import annotations

import os
import shutil
import threading
from contextlib import contextmanager


class Cancelled(Exception):
    """Kullanıcı işlemi iptal etti."""


class Token:
    def __init__(self):
        self._event = threading.Event()

    def set(self):
        self._event.set()

    def is_set(self) -> bool:
        return self._event.is_set()


_local = threading.local()


@contextmanager
def bind(token: "Token | None"):
    """Bu iş parçacığındaki checkpoint() çağrılarını `token`a bağlar."""
    previous = getattr(_local, "token", None)
    _local.token = token
    try:
        yield token
    finally:
        _local.token = previous


def checkpoint():
    """Uzun döngülerde çağrılır: iptal istendiyse Cancelled fırlatır."""
    token = getattr(_local, "token", None)
    if token is not None and token.is_set():
        raise Cancelled()


def discard(files=(), folder: str | None = None):
    """İptalde yarım kalan çıktıları siler (yalnızca bu işlemin ürettiklerini verin)."""
    for f in files:
        try:
            os.remove(f)
        except OSError:
            pass
    if folder:
        shutil.rmtree(folder, ignore_errors=True)
