# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Utilitaires de recherche Node.js, filtrage de suites et formatage."""

import os
from pathlib import Path
import re
import shutil
import sys
from typing import Any, Callable, List, Optional, Set, Tuple
import unittest
import warnings

MAX_DIAG_CHARS: int = 12000
_DOTS_LINE_RE = re.compile(r"^[.FEsu]+$")


def find_node_binary(search_root: Optional[Path] = None) -> Optional[str]:
    """Recherche l'exécutable Node.js dans venv ou PATH."""
    candidates: List[Path] = []
    py_dir: Path = Path(sys.executable).resolve().parent
    candidates.extend([py_dir / "node.exe", py_dir / "node"])
    if search_root is not None:
        for base in (search_root, search_root.parent, search_root.parent.parent):
            for venv_name in (".venv", "venv"):
                candidates.extend([
                    base / venv_name / "Scripts" / "node.exe",
                    base / venv_name / "bin" / "node",
                ])
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    return shutil.which("node.exe") or shutil.which("node")


def truncate_diagnostic(text: str, max_chars: int = MAX_DIAG_CHARS) -> str:
    """Tronque un diagnostic trop long en conservant le début et la fin."""
    if len(text) <= max_chars:
        return text
    half: int = max_chars // 2
    omitted: int = len(text) - max_chars
    return f"{text[:half]}\n... [{omitted} caractères tronqués] ...\n{text[-half:]}"


def _matches_target_id(full_id: str, targets: Set[str]) -> bool:
    """Vérifie si full_id correspond exactement ou par suffixe à targets."""
    short_name: str = full_id.rsplit(".", 1)[-1]
    if full_id in targets or short_name in targets:
        return True
    for target in targets:
        clean_t: str = target.strip()
        if not clean_t:
            continue
        if clean_t.startswith("unittest.loader._FailedTest."):
            mod_suffix: str = clean_t.removeprefix("unittest.loader._FailedTest.")
            if full_id == mod_suffix or full_id.startswith(f"{mod_suffix}."):
                return True
        if full_id.endswith(f".{clean_t}") or clean_t.endswith(f".{full_id}"):
            return True
    return False


def filter_suite_by_ids(
    suite: unittest.TestSuite, test_ids: List[str]
) -> unittest.TestSuite:
    """Filtre récursivement une TestSuite selon des identifiants ou noms."""
    if not test_ids:
        return suite
    targets: Set[str] = set(test_ids)
    filtered = unittest.TestSuite()
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            sub = filter_suite_by_ids(item, test_ids)
            if sub.countTestCases() > 0:
                filtered.addTest(sub)
        elif _matches_target_id(item.id(), targets):
            filtered.addTest(item)
    return filtered


def _strip_unittest_dots(stream_output: str) -> str:
    """Retire la ligne initiale de points (.FEsu) émise par unittest."""
    lines: List[str] = stream_output.strip().splitlines()
    if lines and _DOTS_LINE_RE.match(lines[0].strip()):
        lines.pop(0)
    return "\n".join(lines).lstrip("\r\n")


def _format_suite_diagnostics(
    suite_label: str,
    total_run: int,
    failed_count: int,
    stream_output: str,
    caught: List[warnings.WarningMessage],
) -> str:
    """Formate les sections d'échecs et d'avertissements d'une suite unittest."""
    diag_parts: List[str] = []
    if failed_count > 0:
        clean_out: str = _strip_unittest_dots(stream_output)
        diag_parts.append(
            f"=== ÉCHECS {suite_label} ({failed_count}/{total_run}) ===\n"
            f"{clean_out}"
        )
    if caught:
        warn_lines: List[str] = []
        for warn in caught:
            fname: str = os.path.basename(warn.filename)
            warn_lines.append(
                f"  - {warn.category.__name__}: {warn.message} ({fname}:{warn.lineno})"
            )
        diag_parts.append(
            f"=== WARNINGS {suite_label} ({len(caught)}) ===\n"
            + "\n".join(warn_lines)
        )
    return "\n\n".join(diag_parts)


def file_matches_filter(filepath: str, tokens: List[str]) -> bool:
    """Vérifie si le nom ou le contenu d'un fichier JS correspond au filtre."""
    base_name: str = os.path.basename(filepath)
    for tok in tokens:
        if tok in base_name:
            return True
    with open(filepath, "r", encoding="utf-8", errors="replace") as f_in:
        content: str = f_in.read()
    for tok in tokens:
        if tok in content:
            return True
    return False


def run_node_tests_with_runner(
    tests_dir: str,
    label: str,
    test_filter: Optional[List[str]],
    pattern: Optional[str],
    runner_fn: Callable[..., Any],
) -> Tuple[int, int, str]:
    """Exécute les fichiers *.test.js via une fonction runner injectée."""
    from tests_runner.suite_delegates import parse_node_spec_output

    node_bin = find_node_binary(Path(tests_dir).resolve().parent)
    if not node_bin or not os.path.isdir(tests_dir):
        return 0, 0, ""
    files: List[str] = collect_suite_files(tests_dir, None, "", ".test.js")
    if test_filter:
        files = [f for f in files if file_matches_filter(f, test_filter)]
    if not files:
        return 0, 0, ""
    pat_args: List[str] = ["--test-name-pattern", pattern] if pattern else []
    cmd: List[str] = [node_bin, "--test", "--test-reporter=spec", *pat_args, *files]
    res = runner_fn(cmd, capture_output=True, text=True)
    combined: str = "\n".join(
        p for p in (getattr(res, "stdout", ""), getattr(res, "stderr", "")) if p
    )
    total, failed = parse_node_spec_output(combined)
    if total == 0:
        total = len(files)
    if res.returncode == 0 and failed == 0:
        return total, 0, ""
    failed = max(failed, 1)
    detail: str = combined.strip() or getattr(res, "stderr", "")
    return total, failed, f"ÉCHECS {label} ({failed}/{total})\n{detail}"


def build_node_filter_pattern(test_filter: Optional[List[str]]) -> Optional[str]:
    """Construit la regex --test-name-pattern depuis une liste de jetons."""
    if not test_filter:
        return None
    escaped: List[str] = []
    for tok in test_filter:
        escaped.append(re.escape(tok))
    return "|".join(escaped)


def collect_suite_files(
    tests_dir: str,
    test_files: Optional[List[str]],
    prefix: str,
    suffix: str,
) -> List[str]:
    """Liste les fichiers de tests cibles absolus d'un répertoire."""
    result: List[str] = []
    if test_files:
        for item in test_files:
            result.append(os.path.abspath(item))
        return result
    for fname in sorted(os.listdir(tests_dir)):
        if fname.startswith(prefix) and fname.endswith(suffix):
            result.append(os.path.join(tests_dir, fname))
    return result
