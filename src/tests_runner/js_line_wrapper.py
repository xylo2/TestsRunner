# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Découpage automatique des chaînes, template literals et commentaires JS/TS."""

import json
import re
import subprocess
import textwrap
from typing import Dict, List, Optional, Tuple

from tests_runner.suite_helpers import find_node_binary

_JS_STR_RE = re.compile(r'^(?P<q>["\'])(?P<body>(?:\\.|[^\\])*)(?P=q)$')
_BACKTICK: str = chr(96)
_ESC_SEQ_RE = re.compile(
    r"\\(?:x[0-9a-fA-F]{0,2}|u[0-9a-fA-F]{0,4}|"
    r"U[0-9a-fA-F]{0,8}|N\{[^}]*\}?|[0-7]{1,3}|.)"
)
_SAFE_JS_LHS_RE = re.compile(r"(?:^|[=(\[,:?]|\breturn)\s*$")
_BATCH_CHECK_SCRIPT: str = (
    "const fs = require('fs');\n"
    "const os = require('os');\n"
    "const path = require('path');\n"
    "const { spawnSync } = require('child_process');\n"
    "const items = JSON.parse(fs.readFileSync(0, 'utf8'));\n"
    "const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'tr_js_'));\n"
    "const bad = [];\n"
    "try {\n"
    "  items.forEach(([p, code], i) => {\n"
    "    const f = path.join(tmp, `f_${i}.mjs`);\n"
    "    fs.writeFileSync(f, code, 'utf8');\n"
    "    let r = spawnSync(process.execPath, ['--check', f], { stdio: 'ignore' });\n"
    "    if (r.status !== 0) {\n"
    "      const c = path.join(tmp, `f_${i}.cjs`);\n"
    "      fs.writeFileSync(c, code, 'utf8');\n"
    "      r = spawnSync(process.execPath, ['--check', c], { stdio: 'ignore' });\n"
    "    }\n"
    "    if (r.status !== 0) bad.push(p);\n"
    "  });\n"
    "} finally {\n"
    "  fs.rmSync(tmp, { recursive: true, force: true });\n"
    "}\n"
    "process.stdout.write(JSON.stringify(bad));\n"
)


def _snap_outside_escape(body: str, cut: int) -> int:
    """Recule cut s'il tombe au milieu d'une séquence d'échappement."""
    for match in _ESC_SEQ_RE.finditer(body):
        if match.start() < cut < match.end():
            return match.start()
        if match.start() >= cut:
            break
    while cut > 0 and body[cut - 1] == "\\":
        cut -= 1
    return cut


def split_string_chunks(
    body: str, max_inner: int, first_max: Optional[int] = None
) -> List[str]:
    """Découpe une chaîne aux espaces sans briser les séquences échappées."""
    chunks: List[str] = []
    rem: str = body
    cur_max: int = max(first_max if first_max is not None else max_inner, 12)
    while len(rem) > cur_max:
        cut: int = rem.rfind(" ", 1, cur_max + 1)
        if cut <= 0:
            cut = cur_max
        cut = _snap_outside_escape(rem, cut)
        if cut <= 0:
            return []
        chunks.append(rem[:cut])
        rem = rem[cut:]
        cur_max = max_inner
    if rem:
        chunks.append(rem)
    return chunks if len(chunks) > 1 else []


def wrap_comment_line(line: str, limit: int, prefix_tok: str) -> List[str]:
    """Enveloppe une ligne de commentaire pur sur <= limit colonnes."""
    stripped: str = line.lstrip(" \t")
    if not stripped.startswith(prefix_tok) or "http://" in line or "https://" in line:
        return [line]
    indent: str = line[: len(line) - len(stripped)]
    body: str = stripped[len(prefix_tok) :].strip()
    if not body:
        return [line]
    lead: str = f"{indent}{prefix_tok} "
    avail: int = max(limit - len(lead), 24)
    chunks: List[str] = textwrap.wrap(
        body, width=avail, break_long_words=False, break_on_hyphens=False
    )
    if len(chunks) <= 1:
        return [line]
    return [f"{lead}{part}" for part in chunks]


def _render_template_match(source: str, match: re.Match[str], limit: int) -> str:
    """Convertit un template literal JS/TS sans ${...} ni '\\' en '+'."""
    body: str = match.group(1)
    if "${" in body or "\\" in body or "http://" in body or "https://" in body:
        return match.group(0)
    raw_lines: List[str] = body.split("\n")
    if all(len(ln) <= limit for ln in raw_lines):
        return match.group(0)
    line_start: int = source.rfind("\n", 0, match.start()) + 1
    lead: str = source[line_start : match.start()]
    indent: str = lead[: len(lead) - len(lead.lstrip(" \t"))]
    inner_indent: str = indent + "  "
    max_inner: int = max(limit - len(inner_indent) - 8, 20)
    first_budget: int = max(limit - len(lead) - 8, 16)
    pieces: List[str] = []
    for idx, part in enumerate(raw_lines):
        esc: str = part.replace('"', '\\"')
        if idx + 1 < len(raw_lines):
            esc += "\\n"
        f_lim: Optional[int] = first_budget if idx == 0 else None
        chunks: List[str] = split_string_chunks(esc, max_inner, f_lim) or [esc]
        pieces.extend(chunks)
    wrap_p: bool = not bool(_SAFE_JS_LHS_RE.search(lead))
    open_p: str = "(" if wrap_p else ""
    rendered: List[str] = [f'{open_p}"{pieces[0]}" +']
    for idx in range(1, len(pieces)):
        is_last: bool = idx + 1 == len(pieces)
        suffix: str = (")" if wrap_p else "") if is_last else " +"
        rendered.append(f'{inner_indent}"{pieces[idx]}"{suffix}')
    return "\n".join(rendered)


def _split_one_js_string(line: str, limit: int) -> List[str]:
    """Découpe la première chaîne longue trouvée sur line via '+'."""
    if "http://" in line or "https://" in line:
        return [line]
    indent: str = line[: len(line) - len(line.lstrip(" \t"))]
    inner_indent: str = indent + "  "
    max_inner: int = max(limit - len(inner_indent) - 5, 20)
    for str_match in re.finditer(r'(["\'])(?:\\.|(?!\1)[^\\])*\1', line):
        lit_match = _JS_STR_RE.match(str_match.group(0))
        if not lit_match:
            continue
        before: str = line[: str_match.start()]
        wrap_p: bool = not bool(_SAFE_JS_LHS_RE.search(before))
        first_max: int = max(limit - len(before) - (5 if wrap_p else 4), 16)
        chunks: List[str] = split_string_chunks(
            lit_match.group("body"), max_inner, first_max=first_max
        )
        if not chunks:
            continue
        q: str = lit_match.group("q")
        after: str = line[str_match.end() :]
        open_p: str = "(" if wrap_p else ""
        out: List[str] = [f"{before}{open_p}{q}{chunks[0]}{q} +"]
        for idx in range(1, len(chunks)):
            is_last: bool = idx + 1 == len(chunks)
            close_tok: str = f"){after}" if (is_last and wrap_p) else after
            suffix: str = close_tok if is_last else " +"
            out.append(f"{inner_indent}{q}{chunks[idx]}{q}{suffix}")
        return out
    return [line]


def _wrap_js_string_line(line: str, limit: int) -> List[str]:
    """Découpe itérativement toutes les chaînes > limit d'une ligne JS/TS."""
    current: List[str] = [line]
    for _ in range(8):
        next_lines: List[str] = []
        changed: bool = False
        for item in current:
            if len(item) <= limit:
                next_lines.append(item)
                continue
            pieces: List[str] = _split_one_js_string(item, limit)
            if len(pieces) > 1:
                changed = True
            next_lines.extend(pieces)
        current = next_lines
        if not changed:
            break
    return current


def _validate_js_syntax(candidate: str, ext: str, node_bin: Optional[str]) -> bool:
    """Valide la syntaxe JS via node --check (ignoré pour .ts sans transpileur)."""
    if ext == ".ts":
        return True
    bin_path: Optional[str] = node_bin or find_node_binary()
    if not bin_path:
        return True
    res = subprocess.run(
        [bin_path, "--check"],
        input=candidate,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=10.0,
        check=False,
    )
    return res.returncode == 0


def validate_js_batch(
    candidates: Dict[str, Tuple[str, str]],
    node_bin: Optional[str] = None,
) -> List[str]:
    """Valide la syntaxe ESM/CJS d'un lot {chemin: (original, candidat)}."""
    js_items: List[Tuple[str, str]] = [
        (path, cand)
        for path, (_, cand) in candidates.items()
        if path.lower().endswith(".js")
    ]
    if not js_items:
        return []
    bin_path: Optional[str] = node_bin or find_node_binary()
    if not bin_path:
        return []
    res = subprocess.run(
        [bin_path, "-e", _BATCH_CHECK_SCRIPT],
        input=json.dumps(js_items),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15.0,
        check=False,
    )
    if res.returncode != 0:
        return [
            p
            for p, (_, cand) in candidates.items()
            if p.lower().endswith(".js")
            and not _validate_js_syntax(cand, ".js", bin_path)
        ]
    try:
        parsed = json.loads(res.stdout or "[]")
        return [str(p) for p in parsed] if isinstance(parsed, list) else []
    except ValueError:
        return []


def wrap_js_long_lines(
    source: str,
    limit: int = 88,
    ext: str = ".js",
    node_bin: Optional[str] = None,
    validate: bool = True,
) -> str:
    """Découpe commentaires '//', template literals et chaînes JS/TS > limit."""
    pat = re.compile(_BACKTICK + r"([^" + _BACKTICK + r"\\]*)" + _BACKTICK)
    expanded: str = pat.sub(lambda m: _render_template_match(source, m, limit), source)
    out_lines: List[str] = []
    changed: bool = expanded != source
    for raw_ln in expanded.splitlines():
        if len(raw_ln) <= limit:
            out_lines.append(raw_ln)
            continue
        if raw_ln.lstrip(" \t").startswith("//"):
            wrapped = wrap_comment_line(raw_ln, limit, "//")
        else:
            wrapped = _wrap_js_string_line(raw_ln, limit)
        if len(wrapped) > 1:
            changed = True
        out_lines.extend(wrapped)
    if not changed:
        return source
    candidate: str = "\n".join(out_lines) + ("\n" if source.endswith("\n") else "")
    if not validate:
        return candidate
    return candidate if _validate_js_syntax(candidate, ext, node_bin) else source
