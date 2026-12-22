# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Contrôle de taille effective des fichiers et fonctions sources et de tests."""

import ast
import os
import re
from typing import Iterable, List, Set, Tuple

from tests_runner.effective_lines import (
    count_effective_in_range,
    get_effective_line_set,
)
from tests_runner.js_rules import strip_js_comments_and_strings
from tests_runner.project_files import DEFAULT_EXCLUDED_DIRS, iter_project_files

WARN_FILE_LINES: int = 210
MAX_FILE_LINES: int = 250
WARN_E2E_FILE_LINES: int = 300
MAX_E2E_FILE_LINES: int = 400
WARN_TEST_FILE_LINES: int = 350
MAX_TEST_FILE_LINES: int = 450
WARN_TEST_FUNC_LINES: int = 60
MAX_TEST_FUNC_LINES: int = 90
WARN_CSS_LINES: int = 300
MAX_CSS_LINES: int = 350
WARN_FUNCTION_LINES: int = 35
MAX_FUNCTION_LINES: int = 50
TARGET_EXTENSIONS: Set[str] = {".py", ".js", ".css", ".html"}
E2E_EXTENSIONS: Set[str] = {".py", ".js"}
SKIP_DIRS: Set[str] = set(DEFAULT_EXCLUDED_DIRS) | {"tests"}
JS_FUNC_RE = re.compile(
    r"^\s*(?:async\s+)?(?:function\s+([A-Za-z_$][\w$]*)|"
    r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>|"
    r"([A-Za-z_$][\w$]*)\s*\([^;]*\)\s*\{)"
)
JS_TEST_CASE_RE = re.compile(r"^\s*(?:test|it)\s*\(\s*([\"'`])(.+?)\1")
JS_CONTROL_KEYWORDS: Set[str] = {
    "if",
    "for",
    "while",
    "switch",
    "catch",
    "constructor",
}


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
    """Classe un dépassement de longueur de fonction en warning ou erreur."""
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
    effective_lines: Set[int],
    warn_func_lines: int,
    max_func_lines: int,
) -> Tuple[List[str], List[str]]:
    """Vérifie le nombre de lignes effectives de chaque fonction Python via AST."""
    warnings_out: List[str] = []
    errors_out: List[str] = []
    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError:
        return warnings_out, errors_out
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_ln: int = getattr(node, "end_lineno", node.lineno)
            span: int = count_effective_in_range(node.lineno, end_ln, effective_lines)
            _classify_function_span(
                rel_path,
                node.name,
                node.lineno,
                span,
                warn_func_lines,
                max_func_lines,
                warnings_out,
                errors_out,
            )
    return warnings_out, errors_out


def _extract_js_func_name(line: str, include_test_cases: bool = False) -> str:
    """Extrait le nom d'une fonction JS (ou bloc test/it) ou retourne vide."""
    if include_test_cases and "{" in line:
        tc_match = JS_TEST_CASE_RE.match(line)
        if tc_match:
            raw_title: str = tc_match.group(2).strip()
            return raw_title[:36] if len(raw_title) > 36 else raw_title
    match = JS_FUNC_RE.match(line)
    if not match or "{" not in line:
        return ""
    for grp in match.groups():
        if grp and grp not in JS_CONTROL_KEYWORDS:
            return grp
    return ""


def _brace_delta(raw_line: str) -> int:
    """Calcule la variation nette d'accolades hors chaînes et commentaires."""
    cleaned: str = strip_js_comments_and_strings(raw_line)
    return cleaned.count("{") - cleaned.count("}")


def _check_js_functions(
    lines: List[str],
    rel_path: str,
    effective_lines: Set[int],
    warn_func_lines: int,
    max_func_lines: int,
    include_test_cases: bool = False,
) -> Tuple[List[str], List[str]]:
    """Estime le nombre de lignes effectives des fonctions JavaScript."""
    warnings_out: List[str] = []
    errors_out: List[str] = []
    idx: int = 0
    total: int = len(lines)
    while idx < total:
        func_name: str = ""
        if (idx + 1) in effective_lines:
            func_name = _extract_js_func_name(lines[idx], include_test_cases)
        if not func_name:
            idx += 1
            continue
        depth: int = _brace_delta(lines[idx])
        end_idx: int = idx
        while depth > 0 and end_idx + 1 < total:
            end_idx += 1
            if (end_idx + 1) in effective_lines:
                depth += _brace_delta(lines[end_idx])
        span: int = count_effective_in_range(idx + 1, end_idx + 1, effective_lines)
        _classify_function_span(
            rel_path,
            func_name,
            idx + 1,
            span,
            warn_func_lines,
            max_func_lines,
            warnings_out,
            errors_out,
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
    eff_max: int = max_file_lines
    eff_warn: int = warn_file_lines
    if ext == ".css":
        eff_max = MAX_CSS_LINES
        eff_warn = WARN_CSS_LINES
    if line_count > eff_max:
        file_violations.append(f"{rel_path}: {line_count} lignes > {eff_max}")
    elif line_count >= eff_warn:
        func_warnings.append(
            f"{rel_path}: {line_count} lignes >= {eff_warn} (max {eff_max})"
        )


def _audit_single_file_sizes(
    full_path: str,
    rel_path: str,
    ext: str,
    bounds: Tuple[int, int, int, int],
    out_lists: Tuple[List[str], List[str], List[str]],
    include_js_test_cases: bool = False,
) -> None:
    """Contrôle la taille effective d'un fichier et de ses fonctions."""
    try:
        with open(full_path, "r", encoding="utf-8", errors="replace") as f_in:
            source: str = f_in.read()
    except OSError:
        return
    warn_file, max_file, warn_func, max_func = bounds
    file_violations, func_warnings, func_errors = out_lists
    eff_lines: Set[int] = get_effective_line_set(source, ext)
    _check_file_line_bounds(
        rel_path,
        ext,
        len(eff_lines),
        warn_file,
        max_file,
        file_violations,
        func_warnings,
    )
    w_l: List[str] = []
    e_l: List[str] = []
    if ext == ".py":
        w_l, e_l = _check_python_functions(
            source, rel_path, eff_lines, warn_func, max_func
        )
    elif ext == ".js":
        w_l, e_l = _check_js_functions(
            source.splitlines(),
            rel_path,
            eff_lines,
            warn_func,
            max_func,
            include_test_cases=include_js_test_cases,
        )
    func_warnings.extend(w_l)
    func_errors.extend(e_l)


def check_directory_sizes(
    top_dir: str,
    max_file_lines: int = MAX_FILE_LINES,
    warn_func_lines: int = WARN_FUNCTION_LINES,
    max_func_lines: int = MAX_FUNCTION_LINES,
    warn_file_lines: int = WARN_FILE_LINES,
    extra_excluded: Iterable[str] = (),
) -> Tuple[List[str], List[str], List[str]]:
    """Vérifie le nombre de lignes effectives par fichier et par fonction."""
    out_lists: Tuple[List[str], List[str], List[str]] = ([], [], [])
    bounds: Tuple[int, int, int, int] = (
        warn_file_lines,
        max_file_lines,
        warn_func_lines,
        max_func_lines,
    )
    for full_path, rel_path in iter_project_files(
        top_dir, TARGET_EXTENSIONS, extra_excluded=extra_excluded
    ):
        fname: str = os.path.basename(full_path)
        if fname.startswith("test_") or fname.endswith(".test.js"):
            continue
        ext: str = os.path.splitext(fname)[1].lower()
        _audit_single_file_sizes(full_path, rel_path, ext, bounds, out_lists)
    return out_lists
