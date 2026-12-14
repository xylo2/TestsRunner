# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Contrôle de taille effective des fichiers et fonctions sources."""

import ast
import io
import os
import re
import tokenize
from typing import List, Set, Tuple

from tests_runner.coverage_report import _collect_docstring_lines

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
JS_CONTROL_KEYWORDS: Set[str] = {
    "if", "for", "while", "switch", "catch", "constructor",
}
_PY_IGNORED_TOKENS: Set[int] = {
    tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE,
    tokenize.INDENT, tokenize.DEDENT, tokenize.ENCODING, tokenize.ENDMARKER,
}


def _get_python_effective_lines(source: str) -> Set[int]:
    """Retourne les numéros de lignes Python contenant du code effectif."""
    doc_lines: Set[int] = _collect_docstring_lines(source)
    effective: Set[int] = set()
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        for tok_type, _, start, end, _ in tokens:
            if tok_type in _PY_IGNORED_TOKENS:
                continue
            for ln in range(start[0], end[0] + 1):
                if ln not in doc_lines:
                    effective.add(ln)
    except (tokenize.TokenError, IndentationError):
        for idx, raw_line in enumerate(source.splitlines(), start=1):
            stripped: str = raw_line.strip()
            if stripped and not stripped.startswith("#"):
                effective.add(idx)
    return effective


def _scan_c_style_line(
    raw_line: str, in_block: bool, allow_line_comments: bool
) -> Tuple[bool, bool]:
    """Analyse une ligne JS/CSS et retourne (has_code, in_block)."""
    pos: int = 0
    length: int = len(raw_line)
    has_code: bool = False
    while pos < length:
        if in_block:
            end_blk: int = raw_line.find("*/", pos)
            in_block = end_blk == -1
            pos = length if in_block else end_blk + 2
            continue
        if raw_line[pos].isspace():
            pos += 1
        elif raw_line.startswith("/*", pos):
            in_block = True
            pos += 2
        elif allow_line_comments and raw_line.startswith("//", pos):
            break
        else:
            has_code = True
            pos += 1
    return has_code, in_block
def _get_c_style_effective_lines(source: str, allow_line_comments: bool) -> Set[int]:
    """Retourne les numéros de lignes effectives pour JS ou CSS."""
    effective: Set[int] = set()
    in_block: bool = False
    for idx, raw_line in enumerate(source.splitlines(), start=1):
        has_code, in_block = _scan_c_style_line(
            raw_line, in_block, allow_line_comments
        )
        if has_code:
            effective.add(idx)
    return effective


def _get_effective_line_set(source: str, ext: str) -> Set[int]:
    """Calcule l'ensemble des numéros de lignes de code effectif selon l'extension."""
    if ext == ".py":
        return _get_python_effective_lines(source)
    if ext == ".js":
        return _get_c_style_effective_lines(source, allow_line_comments=True)
    if ext == ".css":
        return _get_c_style_effective_lines(source, allow_line_comments=False)
    return set(range(1, len(source.splitlines()) + 1))


def _count_effective_in_range(
    start_ln: int, end_ln: int, effective_lines: Set[int]
) -> int:
    """Compte les lignes effectives comprises entre start_ln et end_ln inclus."""
    count: int = 0
    for ln in range(start_ln, end_ln + 1):
        if ln in effective_lines:
            count += 1
    return count


def _classify_function_span(
    rel_path: str, func_name: str, start_line: int, span: int,
    warn_func_lines: int, max_func_lines: int,
    func_warnings: List[str], func_errors: List[str],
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
    source: str, rel_path: str, effective_lines: Set[int],
    warn_func_lines: int, max_func_lines: int,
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
            span: int = _count_effective_in_range(node.lineno, end_ln, effective_lines)
            _classify_function_span(
                rel_path, node.name, node.lineno, span,
                warn_func_lines, max_func_lines, warnings_out, errors_out,
            )
    return warnings_out, errors_out


def _extract_js_func_name(line: str) -> str:
    """Extrait le nom d'une déclaration de fonction JS ou retourne vide."""
    match = JS_FUNC_RE.match(line)
    if not match or "{" not in line:
        return ""
    for grp in match.groups():
        if grp and grp not in JS_CONTROL_KEYWORDS:
            return grp
    return ""
def _check_js_functions(
    lines: List[str], rel_path: str, effective_lines: Set[int],
    warn_func_lines: int, max_func_lines: int,
) -> Tuple[List[str], List[str]]:
    """Estime le nombre de lignes effectives des fonctions JavaScript."""
    warnings_out: List[str] = []
    errors_out: List[str] = []
    idx: int = 0
    total: int = len(lines)
    while idx < total:
        func_name: str = ""
        if (idx + 1) in effective_lines:
            func_name = _extract_js_func_name(lines[idx])
        if not func_name:
            idx += 1
            continue
        depth: int = lines[idx].count("{") - lines[idx].count("}")
        end_idx: int = idx
        while depth > 0 and end_idx + 1 < total:
            end_idx += 1
            if (end_idx + 1) in effective_lines:
                depth += lines[end_idx].count("{") - lines[end_idx].count("}")
        span: int = _count_effective_in_range(idx + 1, end_idx + 1, effective_lines)
        _classify_function_span(
            rel_path, func_name, idx + 1, span,
            warn_func_lines, max_func_lines, warnings_out, errors_out,
        )
        idx = end_idx + 1
    return warnings_out, errors_out


def _check_file_line_bounds(
    rel_path: str, ext: str, line_count: int, warn_file_lines: int,
    max_file_lines: int, file_violations: List[str], func_warnings: List[str],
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


def check_directory_sizes(
    top_dir: str, max_file_lines: int = MAX_FILE_LINES,
    warn_func_lines: int = WARN_FUNCTION_LINES,
    max_func_lines: int = MAX_FUNCTION_LINES,
    warn_file_lines: int = WARN_FILE_LINES,
) -> Tuple[List[str], List[str], List[str]]:
    """Vérifie le nombre de lignes effectives par fichier et par fonction."""
    file_violations: List[str] = []
    func_warnings: List[str] = []
    func_errors: List[str] = []
    for curr_root, dirs, files in os.walk(top_dir):
        dirs[:] = sorted(
            d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")
        )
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
            eff_lines: Set[int] = _get_effective_line_set(source, ext)
            _check_file_line_bounds(
                rel_path, ext, len(eff_lines), warn_file_lines,
                max_file_lines, file_violations, func_warnings,
            )
            w_l: List[str] = []
            e_l: List[str] = []
            if ext == ".py":
                w_l, e_l = _check_python_functions(
                    source, rel_path, eff_lines, warn_func_lines, max_func_lines
                )
            elif ext == ".js":
                w_l, e_l = _check_js_functions(
                    source.splitlines(), rel_path, eff_lines,
                    warn_func_lines, max_func_lines,
                )
            func_warnings.extend(w_l)
            func_errors.extend(e_l)
    return file_violations, func_warnings, func_errors
