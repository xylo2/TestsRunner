# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Calcul des numéros de lignes de code effectif (hors commentaires/docstrings)."""

import io
import tokenize
from typing import Set, Tuple

from tests_runner.coverage_report import _collect_docstring_lines

_PY_IGNORED_TOKENS: Set[int] = {
    tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE,
    tokenize.INDENT, tokenize.DEDENT, tokenize.ENCODING, tokenize.ENDMARKER,
}


def get_python_effective_lines(source: str) -> Set[int]:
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


def get_c_style_effective_lines(source: str, allow_line_comments: bool) -> Set[int]:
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


def get_effective_line_set(source: str, ext: str) -> Set[int]:
    """Calcule l'ensemble des numéros de lignes de code effectif selon l'extension."""
    if ext == ".py":
        return get_python_effective_lines(source)
    if ext == ".js":
        return get_c_style_effective_lines(source, allow_line_comments=True)
    if ext == ".css":
        return get_c_style_effective_lines(source, allow_line_comments=False)
    return set(range(1, len(source.splitlines()) + 1))


def count_effective_in_range(
    start_ln: int, end_ln: int, effective_lines: Set[int]
) -> int:
    """Compte les lignes effectives comprises entre start_ln et end_ln inclus."""
    count: int = 0
    for ln in range(start_ln, end_ln + 1):
        if ln in effective_lines:
            count += 1
    return count
