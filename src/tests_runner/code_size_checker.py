# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Contrôle de taille des fichiers sources (.py/.js <= 250l, .css <= 350l)."""

import ast
import os
import re
from typing import List, Set, Tuple

WARN_FILE_LINES: int = 210
MAX_FILE_LINES: int = 250
WARN_CSS_LINES: int = 300
MAX_CSS_LINES: int = 350
WARN_FUNCTION_LINES: int = 35
MAX_FUNCTION_LINES: int = 50
TARGET_EXTENSIONS: Set[str] = {".py", ".js", ".css", ".html"}
SKIP_DIRS: Set[str] = {
    "tests", "__pycache__", ".venv", "venv", ".git",
    ".watch_clipboard", ".native_host", "node_modules", "build", "dist",
}
JS_FUNC_RE = re.compile(
    r"^\s*(?:async\s+)?(?:function\s+([A-Za-z_$][\w$]*)|"
    r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>|"
    r"([A-Za-z_$][\w$]*)\s*\([^;]*\)\s*\{)"
)
JS_CONTROL_KEYWORDS: Set[str] = {"if", "for", "while", "switch", "catch", "constructor"}


def _classify_function_span(
    rel_path: str,
    func_name: str,
    start_line: int,
    span: int,
    warn_func_lines: int,
    max_func_lines: int,
    func_warnings: List[str],
    func_errors: List[str],
) -> None:
    """Classe un dépassement de longueur de fonction en avertissement ou en erreur."""
    if span > max_func_lines:
        func_errors.append(
            f"{rel_path}::{func_name} (ligne {start_line}): "
            f"{span} lignes > {max_func_lines}"
        )
    elif span > warn_func_lines:
        func_warnings.append(
            f"{rel_path}::{func_name} (ligne {start_line}): "
            f"{span} lignes > {warn_func_lines}"
        )
def _check_python_functions(
    source: str,
    rel_path: str,
    warn_func_lines: int,
    max_func_lines: int,
) -> Tuple[List[str], List[str]]:
    """Vérifie la longueur de chaque fonction ou méthode Python via AST."""
    warnings_out: List[str] = []
    errors_out: List[str] = []
    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError:
        return warnings_out, errors_out
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_ln: int = getattr(node, "end_lineno", node.lineno)
            span: int = end_ln - node.lineno + 1
            _classify_function_span(
                rel_path, node.name, node.lineno, span,
                warn_func_lines, max_func_lines, warnings_out, errors_out,
            )
    return warnings_out, errors_out


def _check_js_functions(
    lines: List[str],
    rel_path: str,
    warn_func_lines: int,
    max_func_lines: int,
) -> Tuple[List[str], List[str]]:
    """Estime la longueur des fonctions JavaScript par comptage d'accolades."""
    warnings_out: List[str] = []
    errors_out: List[str] = []
    idx: int = 0
    total: int = len(lines)
    while idx < total:
        match = JS_FUNC_RE.match(lines[idx])
        func_name: str = ""
        if match:
            for grp in match.groups():
                if grp:
                    func_name = grp
                    break
        if (
            not func_name
            or func_name in JS_CONTROL_KEYWORDS
            or "{" not in lines[idx]
        ):
            idx += 1
            continue
        depth: int = lines[idx].count("{") - lines[idx].count("}")
        end_idx: int = idx
        while depth > 0 and end_idx + 1 < total:
            end_idx += 1
            depth += lines[end_idx].count("{") - lines[end_idx].count("}")
        span: int = end_idx - idx + 1
        _classify_function_span(
            rel_path, func_name, idx + 1, span,
            warn_func_lines, max_func_lines, warnings_out, errors_out,
        )
        idx = end_idx + 1
    return warnings_out, errors_out
def _check_file_line_bounds(
    rel_path: str,
    ext: str,
    line_count: int,
    warn_file_lines: int,
    max_file_lines: int,
    file_violations: List[str],
    func_warnings: List[str],
) -> None:
    """Contrôle les plafonds (.css <= 350l, .py/.js <= 250l, .html libre)."""
    if ext == ".html":
        return
    eff_max: int = MAX_CSS_LINES if ext == ".css" else max_file_lines
    eff_warn: int = WARN_CSS_LINES if ext == ".css" else warn_file_lines
    if line_count > eff_max:
        file_violations.append(
            f"{rel_path}: {line_count} lignes > {eff_max} — "
            "vérifie ta méthode de comptage (sauts de ligne / outil Python) "
            "et découpe en classes/modules dédiés"
        )
    elif line_count >= eff_warn:
        func_warnings.append(
            f"{rel_path}: {line_count} lignes >= {eff_warn} "
            f"(max {eff_max}) — vérifie ta méthode de comptage "
            "(sauts de ligne / outil Python) et anticipe le découpage"
        )


def check_directory_sizes(
    top_dir: str,
    max_file_lines: int = MAX_FILE_LINES,
    warn_func_lines: int = WARN_FUNCTION_LINES,
    max_func_lines: int = MAX_FUNCTION_LINES,
    warn_file_lines: int = WARN_FILE_LINES,
) -> Tuple[List[str], List[str], List[str]]:
    """Vérifie le nombre de lignes par fichier et par fonction dans top_dir."""
    file_violations: List[str] = []
    func_warnings: List[str] = []
    func_errors: List[str] = []
    for curr_root, dirs, files in os.walk(top_dir):
        kept_dirs: List[str] = []
        for d_name in sorted(dirs):
            if d_name not in SKIP_DIRS and not d_name.startswith("."):
                kept_dirs.append(d_name)
        dirs[:] = kept_dirs
        for fname in sorted(files):
            ext: str = os.path.splitext(fname)[1].lower()
            is_test: bool = fname.startswith("test_") or fname.endswith(".test.js")
            if ext not in TARGET_EXTENSIONS or is_test:
                continue
            full_path: str = os.path.join(curr_root, fname)
            rel_path: str = os.path.relpath(full_path, top_dir).replace("\\", "/")
            try:
                with open(full_path, "r", encoding="utf-8", errors="replace") as f_in:
                    source: str = f_in.read()
            except OSError:
                continue
            lines: List[str] = source.splitlines()
            _check_file_line_bounds(
                rel_path, ext, len(lines), warn_file_lines,
                max_file_lines, file_violations, func_warnings,
            )
            if ext == ".py":
                w_list, e_list = _check_python_functions(
                    source, rel_path, warn_func_lines, max_func_lines
                )
            elif ext == ".js":
                w_list, e_list = _check_js_functions(
                    lines, rel_path, warn_func_lines, max_func_lines
                )
            else:
                w_list, e_list = [], []
            func_warnings.extend(w_list)
            func_errors.extend(e_list)
    return file_violations, func_warnings, func_errors
