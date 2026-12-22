# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Analyse lexicale des jetons Python pour le découpage des chaînes > 88 col."""

import re
import textwrap
import tokenize
from typing import Dict, List, Optional, Set, Tuple

from tests_runner.js_line_wrapper import _snap_outside_escape

_FSTRING_START = getattr(tokenize, "FSTRING_START", -1)
_FSTRING_END = getattr(tokenize, "FSTRING_END", -1)
_STR_TOKENS: Set[int] = {
    t for t in (tokenize.STRING, _FSTRING_START, _FSTRING_END) if t != -1
}
_TRIVIAL_TOKENS: Set[int] = {
    tokenize.NL,
    tokenize.NEWLINE,
    tokenize.INDENT,
    tokenize.DEDENT,
    tokenize.COMMENT,
    tokenize.ENCODING,
    tokenize.ENDMARKER,
}


def wrap_py_docstring(
    indent: str, q: str, body: str, limit: int
) -> Optional[List[str]]:
    """Enveloppe une docstring Python multi-lignes sur <= limit colonnes."""
    if q in body or body.rstrip().endswith("\\"):
        return None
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
            if any(w.endswith("\\") for w in wrapped):
                return None
            out.extend(f"{indent}{w}" for w in wrapped)
    out.append(f"{indent}{q}")
    return out


def _find_fstring_safe_spaces(body: str) -> List[int]:
    """Repère les indices d'espaces situés hors accolades et guillemets."""
    safe_spaces: List[int] = []
    depth: int = 0
    in_quote: str = ""
    esc: bool = False
    for idx, ch in enumerate(body):
        if esc:
            esc = False
            continue
        if ch == "\\":
            esc = True
            continue
        if in_quote:
            if ch == in_quote:
                in_quote = ""
            continue
        if depth > 0 and ch in ('"', "'"):
            in_quote = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        elif ch == " " and depth == 0 and idx > 0:
            safe_spaces.append(idx)
    return safe_spaces


def split_fstring_chunks(body: str, max_inner: int) -> List[str]:
    """Découpe le corps d'une f-string aux espaces situés hors accolades."""
    safe_spaces: List[int] = _find_fstring_safe_spaces(body)
    chunks: List[str] = []
    start: int = 0
    while len(body) - start > max_inner:
        cands = [p for p in safe_spaces if start < p <= start + max_inner]
        if not cands:
            return []
        cut: int = _snap_outside_escape(body, cands[-1])
        if cut <= start:
            return []
        chunks.append(body[start:cut])
        start = cut
    if start < len(body):
        chunks.append(body[start:])
    return chunks if len(chunks) > 1 else []


def split_code_and_comment(tail: str) -> Tuple[str, str]:
    """Sépare le code restant d'un éventuel commentaire de linter en fin de ligne."""
    comment_match = re.search(r"\s+#.*$", tail)
    if not comment_match:
        return tail, ""
    return tail[: comment_match.start()], comment_match.group(0)


def _is_adjacent_str(
    tokens: List[tokenize.TokenInfo], sig_indices: List[int], pos: int, check_next: bool
) -> bool:
    """Vérifie si le jeton significatif précédent ou suivant est une chaîne."""
    prev_t = tokens[sig_indices[pos - 1]] if pos > 0 else None
    if prev_t is not None and prev_t.type in _STR_TOKENS:
        return True
    if not check_next or pos + 1 >= len(sig_indices):
        return False
    return tokens[sig_indices[pos + 1]].type in _STR_TOKENS


def compute_token_contexts(
    tokens: List[tokenize.TokenInfo],
) -> Dict[Tuple[int, int], bool]:
    """Indique pour chaque début de jeton si des parenthèses sont requises."""
    sig_indices: List[int] = [
        i for i, tok in enumerate(tokens) if tok.type not in _TRIVIAL_TOKENS
    ]
    needs_map: Dict[Tuple[int, int], bool] = {}
    depth: int = 0
    fstr_depth: int = 0
    for pos, tok_idx in enumerate(sig_indices):
        tok: tokenize.TokenInfo = tokens[tok_idx]
        if tok.type in (_FSTRING_START, _FSTRING_END):
            if tok.type == _FSTRING_START and fstr_depth == 0:
                adj = _is_adjacent_str(tokens, sig_indices, pos, check_next=False)
                needs_map[tok.start] = depth == 0 and not (depth > 0 and adj)
            fstr_depth = max(0, fstr_depth + (1 if tok.type == _FSTRING_START else -1))
            continue
        if fstr_depth > 0:
            continue
        adj = _is_adjacent_str(tokens, sig_indices, pos, check_next=True)
        needs_map[tok.start] = depth == 0 and not (depth > 0 and adj)
        if tok.type == tokenize.OP and tok.string in ("(", "[", "{", ")", "]", "}"):
            depth = max(0, depth + (1 if tok.string in ("(", "[", "{") else -1))
    return needs_map


def collect_fstring_spans(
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
