# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Adaptateur unittest pour fonctions test_* (sync/async et fixtures)."""

import asyncio
import importlib.util
import inspect
import os
from pathlib import Path
import shutil
import tempfile
from types import ModuleType
from typing import Any, Callable, Dict, List
import unittest


class SimpleMonkeyPatch:
    """Imite pytest.MonkeyPatch (setenv, delenv, setattr) sans dépendance."""

    def __init__(self) -> None:
        """Initialise la pile d'opérations à restaurer."""
        self._undo: List[Callable[[], None]] = []

    def setenv(self, name: str, value: str) -> None:
        """Définit une variable d'environnement et mémorise son ancien état."""
        had_old: bool = name in os.environ
        old_val: str = os.environ.get(name, "")
        os.environ[name] = str(value)
        self._undo.append(
            lambda: (
                os.environ.__setitem__(name, old_val)
                if had_old
                else os.environ.pop(name, None)
            )
        )

    def delenv(self, name: str, raising: bool = True) -> None:
        """Supprime une variable d'environnement avec restauration."""
        if name not in os.environ:
            if raising:
                raise KeyError(name)
            return
        old_val: str = os.environ[name]
        del os.environ[name]
        self._undo.append(lambda: os.environ.__setitem__(name, old_val))

    def setattr(self, target: Any, name: str, value: Any) -> None:
        """Remplace temporairement un attribut sur un objet ou module."""
        had_attr: bool = hasattr(target, name)
        old_val: Any = getattr(target, name, None)
        setattr(target, name, value)
        self._undo.append(
            lambda: (
                setattr(target, name, old_val) if had_attr else delattr(target, name)
            )
        )

    def undo(self) -> None:
        """Restaure toutes les modifications appliquées dans l'ordre inverse."""
        while self._undo:
            self._undo.pop()()


def _load_conftest_fixtures(tests_dir: str) -> Dict[str, Callable[..., Any]]:
    """Charge les fonctions marquées comme fixtures dans conftest.py."""
    conftest_path: str = os.path.join(tests_dir, "conftest.py")
    fixtures: Dict[str, Callable[..., Any]] = {}
    if not os.path.isfile(conftest_path):
        return fixtures
    spec = importlib.util.spec_from_file_location("_tr_conftest", conftest_path)
    if spec is None or spec.loader is None:
        return fixtures
    mod: ModuleType = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception:
        return fixtures
    for attr_name, obj in inspect.getmembers(mod, inspect.isfunction):
        if hasattr(obj, "_pytestfixturefunction") or attr_name.startswith("temp_"):
            fixtures[attr_name] = obj
    return fixtures


def _collect_module_fixtures(
    mod: ModuleType, shared_fixtures: Dict[str, Callable[..., Any]]
) -> Dict[str, Callable[..., Any]]:
    """Fusionne les fixtures de conftest.py et celles définies dans le module."""
    merged: Dict[str, Callable[..., Any]] = dict(shared_fixtures)
    for attr_name, obj in inspect.getmembers(mod, inspect.isfunction):
        if hasattr(obj, "_pytestfixturefunction"):
            merged[attr_name] = obj
    return merged


def _resolve_call_args(
    fn: Callable[..., Any],
    fixtures: Dict[str, Callable[..., Any]],
    cache: Dict[str, Any],
    cleanups: List[Callable[[], None]],
) -> Dict[str, Any]:
    """Résout récursivement les arguments (tmp_path, monkeypatch, fixtures)."""
    sig = inspect.signature(fn)
    kwargs: Dict[str, Any] = {}
    for param_name in sig.parameters:
        if param_name in cache:
            kwargs[param_name] = cache[param_name]
        elif param_name == "tmp_path":
            tmp_dir: str = tempfile.mkdtemp(prefix="tr_pytest_")
            cleanups.append(lambda d=tmp_dir: shutil.rmtree(d, ignore_errors=True))
            cache[param_name] = Path(tmp_dir)
            kwargs[param_name] = cache[param_name]
        elif param_name == "monkeypatch":
            mp = SimpleMonkeyPatch()
            cleanups.append(mp.undo)
            cache[param_name] = mp
            kwargs[param_name] = mp
        elif param_name in fixtures:
            fix_fn = fixtures[param_name]
            sub_kwargs = _resolve_call_args(fix_fn, fixtures, cache, cleanups)
            cache[param_name] = fix_fn(**sub_kwargs)
            kwargs[param_name] = cache[param_name]
    return kwargs


def _wrap_test_function(
    mod: ModuleType,
    func_name: str,
    func_obj: Callable[..., Any],
    fixtures: Dict[str, Callable[..., Any]],
) -> unittest.TestCase:
    """Enveloppe une fonction test_* dans un unittest.FunctionTestCase."""

    def _runner() -> None:
        """Exécute la fonction de test avec ses fixtures et nettoyages."""
        cache: Dict[str, Any] = {}
        cleanups: List[Callable[[], None]] = []
        try:
            kwargs = _resolve_call_args(func_obj, fixtures, cache, cleanups)
            outcome = func_obj(**kwargs)
            if inspect.iscoroutine(outcome):
                asyncio.run(outcome)
        finally:
            while cleanups:
                cleanups.pop()()

    _runner.__name__ = f"{mod.__name__}.{func_name}"
    _runner.__qualname__ = _runner.__name__
    return unittest.FunctionTestCase(_runner)


def discover_function_tests(start_dir: str, top_level_dir: str) -> unittest.TestSuite:
    """Découvre les fonctions test_* top-level dans test_*.py."""
    suite = unittest.TestSuite()
    if not os.path.isdir(start_dir):
        return suite
    shared_fixtures = _load_conftest_fixtures(start_dir)
    for fname in sorted(os.listdir(start_dir)):
        if not fname.startswith("test_") or not fname.endswith(".py"):
            continue
        fpath: str = os.path.join(start_dir, fname)
        rel_mod: str = os.path.relpath(fpath, top_level_dir)[:-3].replace(os.sep, ".")
        try:
            mod: ModuleType = importlib.import_module(rel_mod)
        except Exception:
            continue
        mod_fixtures = _collect_module_fixtures(mod, shared_fixtures)
        for attr_name, obj in inspect.getmembers(mod, inspect.isfunction):
            if attr_name.startswith("test_") and obj.__module__ == mod.__name__:
                suite.addTest(_wrap_test_function(mod, attr_name, obj, mod_fixtures))
    return suite
