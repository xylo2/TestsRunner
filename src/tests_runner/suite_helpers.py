# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Utilitaires de recherche Node.js, filtrage de suites et formatage."""

import os
from pathlib import Path
import shutil
import sys
from typing import List, Optional, Set
import unittest
import warnings

MAX_DIAG_CHARS: int = 12000


def find_node_binary(search_root: Optional[Path] = None) -> Optional[str]:
    """Recherche l'exécutable Node.js dans l'environnement Python, venv ou PATH."""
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
    """Vérifie si full_id correspond exactement ou par suffixe qualifié à targets."""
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
        diag_parts.append(
            f"=== ÉCHECS {suite_label} ({failed_count}/{total_run}) ===\n"
            f"{stream_output.strip()}"
        )
    if caught:
        warn_lines = [
            f"  - {w.category.__name__}: {w.message} "
            f"({os.path.basename(w.filename)}:{w.lineno})"
            for w in caught
        ]
        diag_parts.append(
            f"=== WARNINGS {suite_label} ({len(caught)}) ===\n"
            + "\n".join(warn_lines)
        )
    return "\n\n".join(diag_parts)
