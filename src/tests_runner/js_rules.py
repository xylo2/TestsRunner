# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Audit et réparation automatique des fichiers sources JavaScript."""

import re
from typing import List, Set, Tuple

JS_FUNC_RE = re.compile(
    r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:"
    r"function\s+([A-Za-z_$][\w$]*)\s*\(|"
    r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*"
    r"(?:async\s*)?\([^)]*\)\s*=>|"
    r"([A-Za-z_$][\w$]*)\s*\([^;]*\)\s*\{)"
)
JS_TEST_CASE_RE = re.compile(r"^\s*(?:test|it)\s*\(\s*([\"'`])(.+?)\1")
JS_CONTROL_WORDS: Set[str] = {
    "if",
    "for",
    "while",
    "switch",
    "catch",
    "constructor",
    "return",
}
JS_STRING_RE = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`')
MAX_JS_CODE_LEN: int = 88


def strip_js_comments_and_strings(line: str) -> str:
    """Retire commentaires et littéraux chaîne d'une ligne JS/TS."""
    no_blk: str = re.sub(r"/\*.*?\*/", "", line)
    no_str: str = JS_STRING_RE.sub('""', no_blk)
    no_bt: str = re.sub(r"`[^`]*", "", no_str)
    slash_idx: int = no_bt.find("//")
    return no_bt[:slash_idx] if slash_idx != -1 else no_bt


def extract_js_func_name(line: str, include_test_cases: bool = False) -> str:
    """Retourne le nom de la fonction (ou test/it) sur line, ou vide."""
    if include_test_cases and "{" in line:
        tc_match = JS_TEST_CASE_RE.match(line)
        if tc_match:
            raw_title: str = tc_match.group(2).strip()
            return raw_title[:36] if len(raw_title) > 36 else raw_title
    match = JS_FUNC_RE.match(line)
    if not match:
        return ""
    for grp in match.groups():
        if grp and grp not in JS_CONTROL_WORDS:
            return grp
    return ""


def _has_preceding_comment(lines: List[str], func_idx: int) -> bool:
    """Indique si un commentaire précède immédiatement func_idx."""
    prev_idx: int = func_idx - 1
    while prev_idx >= 0 and not lines[prev_idx].strip():
        prev_idx -= 1
    if prev_idx < 0:
        return False
    prev_txt: str = lines[prev_idx].strip()
    if "SPDX-License-Identifier:" in prev_txt:
        return False
    if prev_txt.startswith("// Copyright "):
        return False
    return prev_txt.startswith("//") or prev_txt.endswith("*/")


def apply_js_auto_fix(
    full_path: str,
    source: str,
    require_spdx: bool,
    spdx_marker: str,
    spdx_line: str,
    copyright_line: str,
) -> str:
    """Ajoute SPDX et commentaires de fonction manquants en JavaScript."""
    lines: List[str] = source.splitlines()
    changed: bool = False
    js_spdx: str = spdx_line.replace("# ", "// ", 1)
    js_copy: str = copyright_line.replace("# ", "// ", 1)
    if require_spdx and spdx_marker not in source[:300]:
        lines = [js_spdx, js_copy, "", *lines]
        changed = True
    inserts: List[Tuple[int, str]] = []
    for idx, raw_line in enumerate(lines):
        fn_name: str = extract_js_func_name(raw_line)
        if fn_name and not _has_preceding_comment(lines, idx):
            indent_len: int = len(raw_line) - len(raw_line.lstrip(" \t"))
            indent: str = raw_line[:indent_len]
            inserts.append((idx, f"{indent}// Fonction {fn_name}."))
    if not inserts and not changed:
        return source
    for line_idx, doc_line in reversed(inserts):
        lines.insert(line_idx, doc_line)
    new_source: str = "\n".join(lines) + "\n"
    with open(full_path, "w", encoding="utf-8", newline="\n") as f_out:
        f_out.write(new_source)
    return new_source


def audit_js_source(source: str, rel_path: str, violations: List[str]) -> None:
    """Vérifie commentaires de fonction et compacité des lignes JS."""
    lines: List[str] = source.splitlines()
    for idx, raw_line in enumerate(lines, start=1):
        fn_name: str = extract_js_func_name(raw_line)
        if fn_name and not _has_preceding_comment(lines, idx - 1):
            violations.append(
                f"{rel_path}::{fn_name} (ligne {idx}): commentaire de fonction manquant"
            )
        stripped: str = raw_line.strip()
        if not stripped or stripped.startswith(("//", "/*", "*")):
            continue
        clean: str = JS_STRING_RE.sub('""', stripped)
        if clean.startswith("for ") or clean.startswith("for("):
            continue
        semi_count: int = len(re.findall(r";\s*[A-Za-z_$({]", clean))
        if semi_count >= 1 or len(clean) > MAX_JS_CODE_LEN:
            violations.append(
                f"{rel_path} (ligne {idx}): "
                f"ligne JavaScript compactée ({len(clean)} car.)"
            )
