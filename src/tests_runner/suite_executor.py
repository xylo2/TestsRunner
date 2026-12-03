# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Exécution de suites unittest et Node.js avec capture d'avertissements et troncature."""

import io
import os
import subprocess
import sys
from typing import Callable, List, Optional, Tuple
import unittest
import warnings

MAX_DIAG_CHARS: int = 12000


def truncate_diagnostic(text: str, max_chars: int = MAX_DIAG_CHARS) -> str:
    """Tronque un diagnostic trop long en conservant le début et la fin."""
    if len(text) <= max_chars:
        return text
    half: int = max_chars // 2
    omitted: int = len(text) - max_chars
    return f"{text[:half]}\n... [{omitted} caractères tronqués] ...\n{text[-half:]}"


def filter_suite_by_ids(suite: unittest.TestSuite, test_ids: List[str]) -> unittest.TestSuite:
    """Filtre récursivement une TestSuite selon des identifiants ou noms de méthodes."""
    if not test_ids:
        return suite
    targets = set(test_ids)
    filtered = unittest.TestSuite()
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            sub = filter_suite_by_ids(item, test_ids)
            if sub.countTestCases() > 0:
                filtered.addTest(sub)
        else:
            full_id: str = item.id()
            short_name: str = full_id.rsplit(".", 1)[-1]
            if full_id in targets or short_name in targets:
                filtered.addTest(item)
    return filtered


def _resolve_discover_top_dir(start_dir: str, top_level_dir: str) -> str:
    """Retourne top_level_dir si start_dir est un package importable, sinon start_dir."""
    init_file: str = os.path.join(start_dir, "__init__.py")
    if os.path.isfile(init_file):
        return top_level_dir
    return start_dir
def run_unittest_suite(
    start_dir: str,
    top_level_dir: str,
    suite_label: str,
    test_filter: Optional[List[str]] = None,
) -> Tuple[int, int, str]:
    """Découvre et exécute une suite unittest en capturant erreurs et warnings."""
    if not os.path.isdir(start_dir):
        return 0, 0, ""
    if top_level_dir not in sys.path:
        sys.path.insert(0, top_level_dir)
    effective_top: str = _resolve_discover_top_dir(start_dir, top_level_dir)
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=start_dir, pattern="test_*.py", top_level_dir=effective_top)
    if test_filter:
        suite = filter_suite_by_ids(suite, test_filter)
    total_run: int = suite.countTestCases()
    if total_run == 0:
        return 0, 0, ""
    stream = io.StringIO()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        runner = unittest.TextTestRunner(stream=stream, verbosity=1)
        result = runner.run(suite)
    failed_count: int = len(result.failures) + len(result.errors)
    diag_parts: List[str] = []
    if failed_count > 0:
        diag_parts.append(f"=== ÉCHECS {suite_label} ({failed_count}/{total_run}) ===\n{stream.getvalue().strip()}")
    if caught:
        warn_lines = [f"  - {w.category.__name__}: {w.message} ({os.path.basename(w.filename)}:{w.lineno})" for w in caught]
        diag_parts.append(f"=== WARNINGS {suite_label} ({len(caught)}) ===\n" + "\n".join(warn_lines))
    return total_run, failed_count, "\n\n".join(diag_parts)


def run_node_tests(
    tests_dir: str,
    suite_label: str,
    runner_fn: Callable = subprocess.run,
) -> Tuple[int, int, str]:
    """Exécute les fichiers *.test.js via node --test si présents dans tests_dir."""
    if not os.path.isdir(tests_dir):
        return 0, 0, ""
    js_files: List[str] = sorted(
        os.path.join(tests_dir, f) for f in os.listdir(tests_dir) if f.endswith(".test.js")
    )
    if not js_files:
        return 0, 0, ""
    proc = runner_fn(["node", "--test", *js_files], capture_output=True, text=True, check=False)
    output: str = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    if proc.returncode != 0:
        return len(js_files), 1, f"=== ÉCHECS {suite_label} ===\n{output}"
    return len(js_files), 0, ""
