# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Audit statique AST de la qualité des tests (assertions, mocks, trivialité)."""

import ast
import os
from typing import List, Set

from tests_runner.project_files import DEFAULT_EXCLUDED_DIRS

TRIVIAL_METHODS: Set[str] = {
    "assertIsNotNone",
    "assertIsNone",
    "assertTrue",
    "assertFalse",
}
MOCK_ASSERT_PREFIX: str = "assert_called"
MOCK_CALL_NAMES: Set[str] = {"MagicMock", "Mock", "AsyncMock", "patch"}


def _is_trivial_assert(node: ast.AST) -> bool:
    """Indique si un nœud d'assertion est trivial (sans comparaison métier)."""
    if isinstance(node, ast.Assert):
        return isinstance(node.test, ast.Constant)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr not in TRIVIAL_METHODS:
            return False
        if node.func.attr in ("assertTrue", "assertFalse") and node.args:
            return isinstance(node.args[0], ast.Constant)
        return True
    return False


def _is_real_assertion(node: ast.AST) -> bool:
    """Indique si un nœud correspond à une assertion ou attente d'exception."""
    if isinstance(node, ast.Assert):
        return True
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Attribute):
            attr: str = func.attr
            if attr.startswith(MOCK_ASSERT_PREFIX) or attr == "assert_not_called":
                return False
            if attr.startswith("assert") or attr in ("raises", "warns"):
                return True
        if isinstance(func, ast.Name) and func.id in ("raises", "warns"):
            return True
    return False


def _is_mock_operation(node: ast.AST) -> bool:
    """Détecte uniquement les créations de mocks ou patchs (1 par appel)."""
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    if isinstance(func, ast.Name) and func.id in MOCK_CALL_NAMES:
        return True
    if isinstance(func, ast.Attribute):
        attr: str = func.attr
        if attr in MOCK_CALL_NAMES:
            return True
        if (
            attr == "object"
            and isinstance(func.value, ast.Name)
            and func.value.id == "patch"
        ):
            return True
    return False


def _analyze_test_function(
    fn_node: ast.FunctionDef | ast.AsyncFunctionDef, rel_path: str
) -> List[str]:
    """Évalue une fonction test_* et retourne ses anomalies qualité."""
    issues: List[str] = []
    real_asserts: int = 0
    trivial_asserts: int = 0
    mock_ops: int = 0
    for sub in ast.walk(fn_node):
        if sub is not fn_node and isinstance(
            sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        if _is_real_assertion(sub):
            real_asserts += 1
            if _is_trivial_assert(sub):
                trivial_asserts += 1
        elif _is_mock_operation(sub):
            mock_ops += 1
    loc: str = f"{rel_path}::{fn_node.name} (ligne {fn_node.lineno})"
    if real_asserts == 0:
        issues.append(f"{loc}: test sans assertion")
    elif trivial_asserts == real_asserts:
        issues.append(f"{loc}: uniquement des assertions triviales")
    if mock_ops > 0 and mock_ops > real_asserts:
        issues.append(
            f"{loc}: abus de mocks ({mock_ops} mocks > {real_asserts} assertions)"
        )
    return issues


def _audit_test_file(full_path: str, rel_path: str) -> List[str]:
    """Analyse l'arbre syntaxique d'un fichier test_*.py."""
    try:
        with open(full_path, "r", encoding="utf-8", errors="replace") as f_in:
            source: str = f_in.read()
        tree = ast.parse(source, filename=rel_path)
    except (OSError, SyntaxError):
        return []
    findings: List[str] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("test_"):
                findings.extend(_analyze_test_function(node, rel_path))
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if item.name.startswith("test_"):
                        findings.extend(_analyze_test_function(item, rel_path))
    return findings


def check_test_quality(test_dirs: List[str], base_dir: str) -> List[str]:
    """Audite tous les fichiers test_*.py des dossiers fournis."""
    findings: List[str] = []
    seen: Set[str] = set()
    for root_dir in test_dirs:
        if not os.path.isdir(root_dir):
            continue
        for curr_root, dirs, files in os.walk(root_dir):
            dirs[:] = sorted(
                d
                for d in dirs
                if d not in DEFAULT_EXCLUDED_DIRS and not d.startswith(".")
            )
            for fname in sorted(files):
                if not fname.startswith("test_") or not fname.endswith(".py"):
                    continue
                full_path: str = os.path.join(curr_root, fname)
                norm_key: str = os.path.normcase(os.path.realpath(full_path))
                if norm_key in seen:
                    continue
                seen.add(norm_key)
                rel_path: str = os.path.relpath(full_path, base_dir).replace("\\", "/")
                findings.extend(_audit_test_file(full_path, rel_path))
    return findings
