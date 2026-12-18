# Copyright (C) 2026 Efekan Salman
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Çeviri bütünlüğü: her _("...") metninin İngilizcesi var, yer tutucular tutuyor, '_' gölgelenmiyor."""
import ast
import importlib
import pkgutil
import re
from pathlib import Path

import pytest

import i18n
import locales

ROOT = Path(__file__).resolve().parent.parent
SOURCES = sorted(p for p in ROOT.glob("*.py") if p.name not in ("i18n.py",))


def _calls():
    for path in SOURCES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_" and node.args:
                yield path, node, tree


def _tables():
    for m in pkgutil.iter_modules(locales.__path__):
        if m.name.startswith("en_"):
            yield m.name, importlib.import_module(f"locales.{m.name}").EN


def test_every_translatable_string_has_english():
    table = i18n._table()
    missing = []
    for path, node, _tree in _calls():
        arg = node.args[0]
        assert isinstance(arg, ast.Constant) and isinstance(arg.value, str), \
            f"{path.name}:{node.lineno}: _() içine sabit metin verin (f-string/değişken olmaz)"
        if arg.value not in table:
            missing.append(f"{path.name}:{node.lineno}: {arg.value[:60]!r}")
    assert not missing, "Çevirisi yok:\n" + "\n".join(missing)


def test_placeholders_match_between_languages():
    bad = [k for _n, t in _tables() for k, v in t.items()
           if sorted(re.findall(r"\{\w*\}", k)) != sorted(re.findall(r"\{\w*\}", v))]
    assert not bad, bad


def test_no_conflicting_translations():
    seen, conflicts = {}, []
    for name, t in _tables():
        for k, v in t.items():
            if k in seen and seen[k][1] != v:
                conflicts.append(f"{k!r}: {seen[k][0]}={seen[k][1]!r} / {name}={v!r}")
            seen.setdefault(k, (name, v))
    assert not conflicts, "\n".join(conflicts)


def test_underscore_is_never_shadowed():
    """Bir işlevde '_' değişkene atanırsa o işlevdeki _() çağrıları çöker."""
    bad = []
    for path in SOURCES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for fn in ast.walk(tree):
            if isinstance(fn, ast.FunctionDef):
                names = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
                args = {a.arg for a in fn.args.args + fn.args.kwonlyargs}
                if "_" in names | args:
                    bad.append(f"{path.name}:{fn.lineno} {fn.name}")
    assert not bad, bad


def test_english_differs_from_turkish_for_common_labels():
    t = i18n._table()
    for k in ("Birleştir", "Dosya seç", "Kayıt klasörü", "Hata"):
        assert t[k] and t[k] != k
