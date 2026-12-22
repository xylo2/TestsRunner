# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Découpage automatique des chaînes, docstrings et commentaires > 88 col."""

import ast
import io
import os
from pathlib import Path
import re
import textwrap
import tokenize
from typing import Dict, Iterable, List, Optional, Tuple

from tests_runner.js_line_wrapper import (
    split_string_chunks,
    validate_js_batch,
    wrap_comment_line,
    wrap_js_long_lines,
)
from tests_runner.project_files import iter_project_files
from tests_runner.suite_helpers import find_node_binary

MAX_LINE_LEN: int = 88
_FSTRING_START = getattr(tokenize, "FSTRING_START", -1)
_FSTRING_END = getattr(tokenize, "FSTRING_END", -1)
_PY_STR_RE = re.compile(
    r'^(?P<pfx>[fFrRuUbB]{0,2})(?P<q>"""|\'\'\'|"|\')(?P<body>.*)(?P=q)$',
    re.DOTALL,
)


def _wrap_py_docstring(
    indent: str, q: str, body: str, limit: int
) -> Optional[List[str]]:
    """Enveloppe une docstring Python multi-lignes sur <= limit colonnes."""
    avail: int = max(limit - len(indent), 30)
    out: List[str] = [f"{indent}{q}"]
    for raw_ln in body.splitlines():
        clean: str = raw_ln.strip()
        if not clean:
            out.append("")
        elif (
            len(indent) + len(clean) <= limit
            or "http://" in clean
            or "https://" in clean
        ):
            out.append(f"{indent}{clean}")
        else:
            wrapped = textwrap.wrap(
                clean, width=avail, break_long_words=False, break_on_hyphens=False
            )
            out.extend(f"{indent}{w}" for w in wrapped)
    out.append(f"{indent}{q}")
    return out


def _split_fstring_chunks(body: str, max_inner: int) -> List[str]:
    """Découpe le corps d'une f-string aux espaces situés hors accolades."""
    safe_spaces: List[int] = []
    depth: int = 0
    for idx, ch in enumerate(body):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        elif ch == " " and depth == 0 and idx > 0:
            safe_spaces.append(idx)
    chunks: List[str] = []
    start: int = 0
    while len(body) - start > max_inner:
        cands = [p for p in safe_spaces if start < p <= start + max_inner]
        if not cands:
            return []
        cut: int = cands[-1]
        chunks.append(body[start:cut])
        start = cut
    if start < len(body):
        chunks.append(body[start:])
    return chunks if len(chunks) > 1 else []


def _format_py_string_token(
    tok_str: str, line: str, start_col: int, end_col: int, limit: int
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
        return _wrap_py_docstring(indent, q, body, limit)
    if len(q) != 1 or "\n" in body:
        return None
    is_fstr: bool = "f" in pfx.lower()
    inner_indent: str = indent + "    "
    max_inner: int = max(limit - len(inner_indent) - len(pfx) - 2, 20)
    chunks: List[str] = (
        _split_fstring_chunks(body, max_inner)
        if is_fstr
        else split_string_chunks(body, max_inner)
    )
    if not chunks:
        return None
    rebuilt: List[str] = [f"{line[:start_col]}("]
    for part in chunks:
        part_pfx: str = pfx if (not is_fstr or "{" in part) else ""
        rebuilt.append(f"{inner_indent}{part_pfx}{q}{part}{q}")
    closing: str = f"{indent}){line[end_col:]}"
    if "# fmt: skip" not in closing and len(closing) + 13 <= limit:
        closing = f"{closing}  # fmt: skip"
    rebuilt.append(closing)
    return rebuilt


def _collect_fstring_spans(
    tokens: List[tokenize.TokenInfo], lines: List[str]
) -> List[Tuple[int, int, int, str]]:
    """Repère les f-strings Python 3.12+ tenant sur une seule ligne."""
    found: List[Tuple[int, int, int, str]] = []
    depth: int = 0
    start_tok: Optional[tokenize.TokenInfo] = None
    for tok in tokens:
        if tok.type == _FSTRING_START:
            if depth == 0:
                start_tok = tok
            depth += 1
        elif tok.type == _FSTRING_END and depth > 0:
            depth -= 1
            if depth == 0 and start_tok is not None:
                ln_no: int = start_tok.start[0]
                if ln_no == tok.end[0] and 1 <= ln_no <= len(lines):
                    lit: str = lines[ln_no - 1][start_tok.start[1] : tok.end[1]]
                    found.append((ln_no, start_tok.start[1], tok.end[1], lit))
                start_tok = None
    return found


def _collect_py_line_edits(source: str, limit: int) -> Dict[int, List[str]]:
    """Identifie via tokenize les lignes > limit découpables en Python."""
    lines: List[str] = source.splitlines()
    edits: Dict[int, List[str]] = {}
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, IndentationError):
        return edits
    for ln_no, s_col, e_col, lit in _collect_fstring_spans(tokens, lines):
        if len(lines[ln_no - 1]) > limit and ln_no not in edits:
            repl = _format_py_string_token(lit, lines[ln_no - 1], s_col, e_col, limit)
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
            repl = _format_py_string_token(
                tok.string, raw_ln, tok.start[1], tok.end[1], limit
            )
            if repl:
                edits[ln_no] = repl
    return edits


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
        ast.parse(candidate)
    except SyntaxError:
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
