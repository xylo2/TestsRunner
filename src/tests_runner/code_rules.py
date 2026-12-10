# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Audit et correction optionnelle SPDX GPL v3, docstrings et backticks."""

import ast
import os
import re
from typing import List, Set, Tuple

SKIP_DIRS: Set[str] = {
    "tests", "__pycache__", ".venv", "venv", ".git",
    ".watch_clipboard", ".native_host", "node_modules", "build", "dist",
}
SPDX_LINE: str = "# SPDX-License-Identifier: GPL-3.0-or-later"
COPYRIGHT_LINE: str = "# Copyright (C) 2026 Utilisateur_A"
SPDX_MARKER: str = "SPDX-License-Identifier: GPL-3.0-or-later"


def _collect_docstring_inserts(
    tree: ast.Module, lines: List[str], full_path: str
) -> List[Tuple[int, str]]:
    """Calcule les positions d'insertion des docstrings manquantes."""
    inserts: List[Tuple[int, str]] = []
    if not ast.get_docstring(tree):
        ins_ln: int = 0
        while ins_ln < len(lines) and (
            lines[ins_ln].startswith("#") or not lines[ins_ln].strip()
        ):
            ins_ln += 1
        mod_name: str = os.path.basename(full_path)
        inserts.append((ins_ln, f'"""Module {mod_name}."""'))
    for node in ast.walk(tree):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if not ast.get_docstring(node) and node.body:
                first_stmt = next(iter(node.body))
                col: int = getattr(first_stmt, "col_offset", node.col_offset + 4)
                kind: str = "Classe" if isinstance(node, ast.ClassDef) else "Fonction"
                inserts.append(
                    (first_stmt.lineno - 1, f'{" " * col}"""{kind} {node.name}."""')
                )
    return inserts


def _apply_auto_fix(full_path: str, source: str, require_spdx: bool) -> str:
    """Insère SPDX et docstrings minimales manquantes dans un fichier Python."""
    lines: List[str] = source.splitlines()
    changed: bool = False
    if require_spdx and SPDX_MARKER not in source[:300]:
        lines = [SPDX_LINE, COPYRIGHT_LINE, *lines]
        changed = True
    updated_src: str = "\n".join(lines)
    try:
        tree = ast.parse(updated_src, filename=full_path)
    except SyntaxError:
        return source
    inserts: List[Tuple[int, str]] = _collect_docstring_inserts(tree, lines, full_path)
    if not inserts and not changed:
        return source
    for line_idx, doc_line in sorted(inserts, key=lambda x: x[0], reverse=True):
        lines.insert(line_idx, doc_line)
    new_source: str = "\n".join(lines) + "\n"
    with open(full_path, "w", encoding="utf-8", newline="\n") as f_out:
        f_out.write(new_source)
    return new_source
def _check_compact_python(tree: ast.Module, rel_path: str, violations: List[str]) -> None:
    """Détecte les instructions multiples ou blocs if/for/while compactés sur une ligne."""
    reported: Set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While)) and node.body:
            if node.body[0].lineno == node.lineno and node.lineno not in reported:
                reported.add(node.lineno)
                kind: str = type(node).__name__.lower()
                violations.append(f"{rel_path} (ligne {node.lineno}): bloc '{kind}' compacté sur une seule ligne")
        for attr in ("body", "orelse", "finalbody"):
            stmts = getattr(node, attr, None)
            if not isinstance(stmts, list) or len(stmts) < 2:
                continue
            prev_ln: int = -1
            for stmt in stmts:
                ln: int = getattr(stmt, "lineno", -1)
                if ln == prev_ln and ln not in reported:
                    reported.add(ln)
                    violations.append(f"{rel_path} (ligne {ln}): plusieurs instructions compactées sur une seule ligne")
                prev_ln = ln


def _check_compact_js(source: str, rel_path: str, violations: List[str]) -> None:
    """Détecte les lignes JavaScript compactées (>= 6 instructions ou > 550 car.)."""
    str_re = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`')
    for idx, raw_line in enumerate(source.splitlines(), start=1):
        stripped: str = raw_line.strip()
        if not stripped or stripped.startswith(("//", "/*", "*")):
            continue
        clean: str = str_re.sub('""', stripped)
        if clean.startswith("for ") or clean.startswith("for("):
            continue
        semi_count: int = len(re.findall(r";\s*[A-Za-z_$({]", clean))
        if semi_count >= 6 or len(raw_line) > 550:
            violations.append(f"{rel_path} (ligne {idx}): ligne JavaScript compactée ({len(raw_line)} car.)")


def _audit_python_ast(source: str, rel_path: str, violations: List[str]) -> None:
    """Vérifie la présence de docstrings et l'absence de lignes compactées."""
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
                violations.append(
                    f"{rel_path}::{node.name} (ligne {node.lineno}): docstring manquante"
                )
    _check_compact_python(tree, rel_path, violations)


def _check_single_file(
    full_path: str,
    rel_path: str,
    ext: str,
    fname: str,
    require_spdx: bool,
    auto_fix: bool,
    triple_ticks: str,
    violations: List[str],
) -> None:
    """Contrôle SPDX, backticks et AST sur un fichier source donné."""
    try:
        with open(full_path, "r", encoding="utf-8", errors="replace") as f_in:
            source: str = f_in.read()
    except OSError:
        return
    if auto_fix and ext == ".py" and fname != "__init__.py":
        source = _apply_auto_fix(full_path, source, require_spdx)
    if triple_ticks in source:
        violations.append(f"{rel_path}: séquence littérale de 3 backticks interdite")
    if require_spdx and fname != "__init__.py" and SPDX_MARKER not in source[:300]:
        violations.append(f"{rel_path}: en-tête SPDX GPL-3.0-or-later manquant")
    if ext == ".py" and fname != "__init__.py":
        _audit_python_ast(source, rel_path, violations)
    elif ext == ".js":
        _check_compact_js(source, rel_path, violations)


def check_directory_rules(
    top_dir: str, require_spdx: bool = True, auto_fix: bool = False
) -> List[str]:
    """Audite SPDX GPL v3, docstrings et absence de triples backticks."""
    violations: List[str] = []
    triple_ticks: str = chr(96) * 3
    for curr_root, dirs, files in os.walk(top_dir):
        dirs[:] = sorted(
            d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")
        )
        for fname in sorted(files):
            ext: str = os.path.splitext(fname)[1].lower()
            if ext not in (".py", ".js"):
                continue
            if fname.startswith("test_") or fname.endswith(".test.js"):
                continue
            full_path: str = os.path.join(curr_root, fname)
            rel_path: str = os.path.relpath(full_path, top_dir).replace("\\", "/")
            _check_single_file(
                full_path, rel_path, ext, fname,
                require_spdx, auto_fix, triple_ticks, violations,
            )
    return violations
