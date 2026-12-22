# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Découpage automatique des chaînes, docstrings et commentaires > 88 col."""

import ast
import io
import os
from pathlib import Path
import re
import tokenize
from typing import Dict, Iterable, List, Optional, Tuple

from tests_runner.js_line_wrapper import (
    split_string_chunks,
    validate_js_batch,
    wrap_comment_line,
    wrap_js_long_lines,
)
from tests_runner.project_files import iter_project_files
from tests_runner.py_line_tokens import (
    collect_fstring_spans,
    compute_token_contexts,
    split_code_and_comment,
    split_fstring_chunks,
    wrap_py_docstring,
)
from tests_runner.suite_helpers import find_node_binary

MAX_LINE_LEN: int = 88
_PY_STR_RE = re.compile(
    r'^(?P<pfx>[fFrRuUbB]{0,2})(?P<q>"""|\'\'\'|"|\')(?P<body>.*)(?P=q)$',
    re.DOTALL,
)


def _render_string_segments(
    line: str,
    start_col: int,
    end_col: int,
    indent: str,
    inner_indent: str,
    pfx: str,
    q: str,
    chunks: List[str],
    is_fstr: bool,
    needs_parens: bool,
    limit: int,
) -> List[str]:
    """Assemble les morceaux de chaîne avec ou sans parenthèses."""
    code_tail, end_comment = split_code_and_comment(line[end_col:])
    if not needs_parens:
        rebuilt: List[str] = []
        for idx, part in enumerate(chunks):
            part_pfx: str = pfx if (not is_fstr or "{" in part) else ""
            head: str = line[:start_col] if idx == 0 else inner_indent
            tail: str = (
                f"{code_tail}{end_comment}"
                if idx + 1 == len(chunks)
                else (end_comment if idx == 0 else "")
            )
            rebuilt.append(f"{head}{part_pfx}{q}{part}{q}{tail}")
        return rebuilt
    rebuilt = [f"{line[:start_col]}({end_comment}"]
    for part in chunks:
        part_pfx = pfx if (not is_fstr or "{" in part) else ""
        rebuilt.append(f"{inner_indent}{part_pfx}{q}{part}{q}")
    closing: str = f"{indent}){code_tail}"
    if "# fmt: skip" not in closing and len(closing) + 13 <= limit:
        closing = f"{closing}  # fmt: skip"
    rebuilt.append(closing)
    return rebuilt


def _format_py_string_token(
    tok_str: str,
    line: str,
    start_col: int,
    end_col: int,
    limit: int,
    needs_parens: bool = True,
) -> Optional[List[str]]:
    """Découpe un jeton STRING/f-string en concaténation implicite."""
    match = _PY_STR_RE.match(tok_str)
    if not match or "http://" in tok_str or "https://" in tok_str:
        return None
    pfx: str = match.group("pfx")
    q: str = match.group("q")
    body: str = match.group("body")
    indent: str = line[: len(line) - len(line.lstrip(" \t"))]
    if q in ('"""', "'''") and line[:start_col].strip() == "":
        return wrap_py_docstring(indent, q, body, limit)
    if len(q) != 1 or "\n" in body or "r" in pfx.lower():
        return None
    is_fstr: bool = "f" in pfx.lower()
    inner_indent: str = indent + ("    " if needs_parens else "")
    max_inner: int = max(limit - len(inner_indent) - len(pfx) - 2, 20)
    chunks: List[str] = (
        split_fstring_chunks(body, max_inner)
        if is_fstr
        else split_string_chunks(body, max_inner)
    )
    if not chunks:
        return None
    return _render_string_segments(
        line,
        start_col,
        end_col,
        indent,
        inner_indent,
        pfx,
        q,
        chunks,
        is_fstr,
        needs_parens,
        limit,
    )


def _collect_py_line_edits(source: str, limit: int) -> Dict[int, List[str]]:
    """Identifie via tokenize les lignes > limit découpables en Python."""
    lines: List[str] = source.splitlines()
    edits: Dict[int, List[str]] = {}
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, IndentationError):
        return edits
    needs_map: Dict[Tuple[int, int], bool] = compute_token_contexts(tokens)
    for ln_no, s_col, e_col, lit in collect_fstring_spans(tokens, lines):
        if len(lines[ln_no - 1]) > limit and ln_no not in edits:
            need_p: bool = needs_map.get((ln_no, s_col), True)
            repl = _format_py_string_token(
                lit, lines[ln_no - 1], s_col, e_col, limit, needs_parens=need_p
            )
            if repl:
                edits[ln_no] = repl
    for tok in tokens:
        ln_no = tok.start[0]
        if (
            tok.start[0] != tok.end[0]
            or ln_no < 1
            or ln_no > len(lines)
            or ln_no in edits
        ):
            continue
        raw_ln: str = lines[ln_no - 1]
        if len(raw_ln) <= limit:
            continue
        if tok.type == tokenize.COMMENT and raw_ln[: tok.start[1]].strip() == "":
            wrapped = wrap_comment_line(raw_ln, limit, "#")
            if len(wrapped) > 1:
                edits[ln_no] = wrapped
        elif tok.type == tokenize.STRING:
            need_p = needs_map.get(tok.start, True)
            repl = _format_py_string_token(
                tok.string,
                raw_ln,
                tok.start[1],
                tok.end[1],
                limit,
                needs_parens=need_p,
            )
            if repl:
                edits[ln_no] = repl
    return edits


def _has_callable_string_node(tree: ast.AST) -> bool:
    """Détecte tout appel ast.Call ayant une str ou f-string pour cible."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            target = node.func
            if isinstance(target, ast.JoinedStr):
                return True
            if isinstance(target, ast.Constant) and isinstance(target.value, str):
                return True
    return False


def wrap_python_long_lines(source: str, limit: int = MAX_LINE_LEN) -> str:
    """Découpe chaînes/commentaires > limit en Python avec validation AST."""
    edits: Dict[int, List[str]] = _collect_py_line_edits(source, limit)
    if not edits:
        return source
    out_lines: List[str] = []
    for idx, raw_ln in enumerate(source.splitlines(), start=1):
        out_lines.extend(edits[idx] if idx in edits else [raw_ln])
    candidate: str = "\n".join(out_lines) + ("\n" if source.endswith("\n") else "")
    try:
        tree = ast.parse(candidate)
    except SyntaxError:
        return source
    if _has_callable_string_node(tree):
        return source
    return candidate


def wrap_file_long_lines(
    full_path: str,
    source: str,
    limit: int = MAX_LINE_LEN,
    node_bin: Optional[str] = None,
) -> str:
    """Découpe les lignes > limit d'un fichier .py, .js ou .ts et sauvegarde."""
    ext: str = os.path.splitext(full_path)[1].lower()
    if ext == ".py":
        updated: str = wrap_python_long_lines(source, limit)
    elif ext in (".js", ".ts"):
        updated = wrap_js_long_lines(source, limit, ext=ext, node_bin=node_bin)
    else:
        return source
    if updated != source:
        Path(full_path).write_text(updated, encoding="utf-8", newline="\n")
    return updated


def wrap_directory_long_lines(
    scan_dirs: List[str],
    project_root: str,
    limit: int = MAX_LINE_LEN,
    extra_excluded: Iterable[str] = (),
) -> int:
    """Découpe les lignes longues multi-fichiers avec validation JS groupée."""
    node_bin: Optional[str] = find_node_binary(Path(project_root))
    modified: int = 0
    js_batch: Dict[str, Tuple[str, str]] = {}
    for top_dir in scan_dirs:
        for fpath, _ in iter_project_files(
            top_dir, {".py", ".js", ".ts"}, extra_excluded=extra_excluded
        ):
            fname: str = os.path.basename(fpath)
            if fname.startswith("test_") or fname.endswith(".test.js"):
                continue
            ext: str = os.path.splitext(fname)[1].lower()
            src: str = Path(fpath).read_text(encoding="utf-8", errors="replace")
            if ext == ".py":
                if wrap_file_long_lines(fpath, src, limit, node_bin) != src:
                    modified += 1
            else:
                cand: str = wrap_js_long_lines(
                    src, limit, ext=ext, node_bin=node_bin, validate=False
                )
                if cand != src:
                    js_batch[fpath] = (src, cand)
    invalid_js: set[str] = set(validate_js_batch(js_batch, node_bin=node_bin))
    for fpath, (_, cand) in js_batch.items():
        if fpath not in invalid_js:
            Path(fpath).write_text(cand, encoding="utf-8", newline="\n")
            modified += 1
    return modified
