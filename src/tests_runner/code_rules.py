# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Audit et correction optionnelle SPDX GPL v3, docstrings et backticks."""

import ast
import os
from typing import List, Set, Tuple

from tests_runner.js_rules import apply_js_auto_fix, audit_js_source

SKIP_DIRS: Set[str] = {
    "tests", "__pycache__", ".venv", "venv", ".git",
    ".watch_clipboard", ".native_host", "node_modules", "build", "dist",
}
SPDX_LINE: str = "# SPDX-License-Identifier: GPL-3.0-or-later"
COPYRIGHT_LINE: str = "# Copyright (C) 2026 Utilisateur_A"
SPDX_MARKER: str = "SPDX-License-Identifier: GPL-3.0-or-later"
COMP_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
MAX_COMP_LINE_LEN: int = 88
MAX_PY_LINE_LEN: int = 88
RULE_EXTENSIONS: Set[str] = {".py", ".js", ".css", ".html"}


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
                doc: str = f'{" " * col}"""{kind} {node.name}."""'
                inserts.append((first_stmt.lineno - 1, doc))
    return inserts


def _apply_auto_fix(full_path: str, source: str, require_spdx: bool) -> str:
    """Insère SPDX et docstrings minimales manquantes en Python."""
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
    inserts: List[Tuple[int, str]] = _collect_docstring_inserts(
        tree, lines, full_path
    )
    if not inserts and not changed:
        return source
    for line_idx, doc_line in sorted(inserts, key=lambda x: x[0], reverse=True):
        lines.insert(line_idx, doc_line)
    new_source: str = "\n".join(lines) + "\n"
    with open(full_path, "w", encoding="utf-8", newline="\n") as f_out:
        f_out.write(new_source)
    return new_source


def _has_nested_comprehension(node: ast.AST) -> bool:
    """Indique si une compréhension contient une autre compréhension."""
    for child in ast.iter_child_nodes(node):
        for sub in ast.walk(child):
            if isinstance(sub, COMP_NODES):
                return True
    return False


def _max_span_line_len(node: ast.AST, lines: List[str]) -> int:
    """Retourne la longueur maximale des lignes couvertes par node."""
    start_idx: int = max(getattr(node, "lineno", 1) - 1, 0)
    end_idx: int = min(getattr(node, "end_lineno", start_idx + 1), len(lines))
    max_len: int = 0
    for idx in range(start_idx, end_idx):
        line_len: int = len(lines[idx])
        if line_len > max_len:
            max_len = line_len
    return max_len


def _check_comprehensions(
    tree: ast.Module, source: str, rel_path: str, violations: List[str]
) -> Set[int]:
    """Bloque les compréhensions longues, multi-clauses ou imbriquées."""
    lines: List[str] = source.splitlines()
    reported_lines: Set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, COMP_NODES):
            continue
        ln: int = node.lineno
        total_ifs: int = sum(len(gen.ifs) for gen in node.generators)
        max_len: int = _max_span_line_len(node, lines)
        if len(node.generators) > 1:
            violations.append(
                f"{rel_path} (ligne {ln}): compréhension multi-générateurs interdite"
            )
        elif total_ifs > 1:
            violations.append(
                f"{rel_path} (ligne {ln}): compréhension avec > 1 filtre if interdite"
            )
        elif _has_nested_comprehension(node):
            violations.append(
                f"{rel_path} (ligne {ln}): compréhension imbriquée interdite"
            )
        elif max_len > MAX_COMP_LINE_LEN:
            reported_lines.update(range(ln, getattr(node, "end_lineno", ln) + 1))
            violations.append(
                f"{rel_path} (ligne {ln}): compréhension > {MAX_COMP_LINE_LEN} car. "
                f"({max_len} car.)"
            )
    return reported_lines
def _check_python_line_lengths(
    source: str, rel_path: str, skip_lines: Set[int], violations: List[str]
) -> None:
    """Vérifie qu'aucune ligne Python ne dépasse MAX_PY_LINE_LEN caractères."""
    for ln_idx, line in enumerate(source.splitlines(), start=1):
        if ln_idx in skip_lines or len(line) <= MAX_PY_LINE_LEN:
            continue
        if "http://" in line or "https://" in line:
            continue
        violations.append(
            f"{rel_path} (ligne {ln_idx}): ligne > {MAX_PY_LINE_LEN} car. "
            f"({len(line)} car.)"
        )


def _check_compact_python(
    tree: ast.Module, rel_path: str, violations: List[str]
) -> None:
    """Détecte les instructions multiples ou blocs compactés sur une ligne."""
    reported: Set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While)) and node.body:
            if node.body[0].lineno == node.lineno and node.lineno not in reported:
                reported.add(node.lineno)
                kind: str = type(node).__name__.lower()
                violations.append(
                    f"{rel_path} (ligne {node.lineno}): "
                    f"bloc '{kind}' compacté sur une seule ligne"
                )
        for attr in ("body", "orelse", "finalbody"):
            stmts = getattr(node, attr, None)
            if not isinstance(stmts, list) or len(stmts) < 2:
                continue
            prev_ln: int = -1
            for stmt in stmts:
                ln: int = getattr(stmt, "lineno", -1)
                if ln == prev_ln and ln not in reported:
                    reported.add(ln)
                    violations.append(
                        f"{rel_path} (ligne {ln}): "
                        "plusieurs instructions compactées sur une seule ligne"
                    )
                prev_ln = ln


def _audit_python_ast(source: str, rel_path: str, violations: List[str]) -> None:
    """Vérifie docstrings, longueurs de lignes, compréhensions et compacité."""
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
                    f"{rel_path}::{node.name} (ligne {node.lineno}): "
                    "docstring manquante"
                )
    comp_lines: Set[int] = _check_comprehensions(tree, source, rel_path, violations)
    _check_python_line_lengths(source, rel_path, comp_lines, violations)
    _check_compact_python(tree, rel_path, violations)


def _check_single_file(
    full_path: str, rel_path: str, ext: str, fname: str,
    require_spdx: bool, auto_fix: bool, triple_ticks: str, violations: List[str],
) -> None:
    """Contrôle SPDX, backticks et règles syntaxiques sur un fichier source."""
    try:
        with open(full_path, "r", encoding="utf-8", errors="replace") as f_in:
            source: str = f_in.read()
    except OSError:
        return
    if auto_fix and ext == ".py" and fname != "__init__.py":
        source = _apply_auto_fix(full_path, source, require_spdx)
    elif auto_fix and ext == ".js":
        source = apply_js_auto_fix(
            full_path, source, require_spdx, SPDX_MARKER, SPDX_LINE, COPYRIGHT_LINE
        )
    if triple_ticks in source:
        violations.append(f"{rel_path}: séquence littérale de 3 backticks interdite")
    if ext in (".py", ".js") and require_spdx and fname != "__init__.py":
        if SPDX_MARKER not in source[:300]:
            violations.append(f"{rel_path}: en-tête SPDX GPL-3.0-or-later manquant")
    if ext == ".py" and fname != "__init__.py":
        _audit_python_ast(source, rel_path, violations)
    elif ext == ".js":
        audit_js_source(source, rel_path, violations)


def check_directory_rules(
    top_dir: str, require_spdx: bool = True, auto_fix: bool = False
) -> List[str]:
    """Audite SPDX, commentaires/docstrings, compacité et backticks."""
    violations: List[str] = []
    triple_ticks: str = chr(96) * 3
    for curr_root, dirs, files in os.walk(top_dir):
        kept_dirs: List[str] = []
        for d_name in sorted(dirs):
            if d_name not in SKIP_DIRS and not d_name.startswith("."):
                kept_dirs.append(d_name)
        dirs[:] = kept_dirs
        for fname in sorted(files):
            ext: str = os.path.splitext(fname)[1].lower()
            if ext not in RULE_EXTENSIONS:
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
