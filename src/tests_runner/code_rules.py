# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Audit des règles de code IA : en-tête SPDX GPL v3, docstrings et triples backticks."""

import ast
import os
from typing import List, Set

SKIP_DIRS: Set[str] = {
    "tests", "__pycache__", ".venv", "venv", ".git",
    ".watch_clipboard", ".native_host", "node_modules", "build", "dist",
}
SPDX_MARKER: str = "SPDX-License-Identifier: GPL-3.0-or-later"


def _audit_python_ast(source: str, rel_path: str, violations: List[str]) -> None:
    """Vérifie la présence de docstrings sur le module, les classes et fonctions Python."""
    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError as exc:
        violations.append(f"{rel_path}: SyntaxError ligne {exc.lineno}")
        return
    if not ast.get_docstring(tree):
        violations.append(f"{rel_path}: docstring de module manquante")
    for node in ast.walk(tree):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if not ast.get_docstring(node):
                violations.append(f"{rel_path}::{node.name} (ligne {node.lineno}): docstring manquante")


def check_directory_rules(top_dir: str, require_spdx: bool = True) -> List[str]:
    """Audite SPDX GPL v3, docstrings et absence de triples backticks littéraux."""
    violations: List[str] = []
    triple_ticks: str = chr(96) * 3
    for curr_root, dirs, files in os.walk(top_dir):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for fname in sorted(files):
            ext: str = os.path.splitext(fname)[1].lower()
            if ext not in (".py", ".js") or fname.startswith("test_") or fname.endswith(".test.js"):
                continue
            full_path: str = os.path.join(curr_root, fname)
            rel_path: str = os.path.relpath(full_path, top_dir).replace("\\", "/")
            try:
                with open(full_path, "r", encoding="utf-8", errors="replace") as f_in:
                    source: str = f_in.read()
            except OSError:
                continue
            if triple_ticks in source:
                violations.append(f"{rel_path}: séquence littérale de 3 backticks interdite")
            if require_spdx and fname != "__init__.py" and SPDX_MARKER not in source[:300]:
                violations.append(f"{rel_path}: en-tête SPDX GPL-3.0-or-later manquant")
            if ext == ".py" and fname != "__init__.py":
                _audit_python_ast(source, rel_path, violations)
    return violations
