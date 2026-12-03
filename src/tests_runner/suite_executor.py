# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Exécution de suites unittest, fonctions test_* et Node.js."""

import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any, Callable, List, Optional, Tuple
import unittest
import warnings

from tests_runner.function_test_adapter import discover_function_tests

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


def filter_suite_by_ids(
    suite: unittest.TestSuite, test_ids: List[str]
) -> unittest.TestSuite:
    """Filtre récursivement une TestSuite selon des identifiants ou noms."""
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
class _LiveProgressTestResult(unittest.TextTestResult):
    """Affiche en direct chaque test exécuté sur stdout pour la console UI."""

    def __init__(
        self, stream: Any, descriptions: bool, verbosity: int, total_tests: int
    ) -> None:
        """Initialise le suivi d'avancement avec le nombre total de tests."""
        super().__init__(stream, descriptions, verbosity)
        self.total_tests: int = total_tests
        self.completed_tests: int = 0

    def startTest(self, test: unittest.TestCase) -> None:
        """Notifie le démarrage d'un test sur stdout avec vidage immédiat."""
        super().startTest(test)
        current_idx: int = self.completed_tests + 1
        short_id: str = test.id().rsplit(".", 2)[-2:]
        label: str = ".".join(short_id) if isinstance(short_id, list) else test.id()
        print(f"[{current_idx}/{self.total_tests}] {label}", flush=True)

    def stopTest(self, test: unittest.TestCase) -> None:
        """Incrémente le compteur de tests terminés."""
        self.completed_tests += 1
        super().stopTest(test)


def _resolve_discover_top_dir(start_dir: str, top_level_dir: str) -> str:
    """Retourne le parent de tests/ si tests est un package, sinon start_dir."""
    suite_root: str = os.path.dirname(os.path.abspath(start_dir))
    for p_entry in (suite_root, top_level_dir):
        if p_entry and p_entry not in sys.path:
            sys.path.insert(0, p_entry)
    for mod_key in [k for k in sys.modules if k == "tests" or k.startswith("tests.")]:
        del sys.modules[mod_key]
    init_file: str = os.path.join(start_dir, "__init__.py")
    if os.path.isfile(init_file):
        if os.path.normcase(suite_root) != os.path.normcase(os.path.abspath(top_level_dir)):
            return suite_root
        return top_level_dir
    return start_dir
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


def run_unittest_suite(
    start_dir: str,
    top_level_dir: str,
    suite_label: str,
    test_filter: Optional[List[str]] = None,
) -> Tuple[int, int, str]:
    """Découvre et exécute unittest.TestCase ainsi que les fonctions test_*."""
    if not os.path.isdir(start_dir):
        return 0, 0, ""
    effective_top: str = _resolve_discover_top_dir(start_dir, top_level_dir)
    suite = unittest.TestLoader().discover(
        start_dir=start_dir, pattern="test_*.py", top_level_dir=effective_top
    )
    fn_suite = discover_function_tests(start_dir, effective_top)
    if fn_suite.countTestCases() > 0:
        suite.addTest(fn_suite)
    if test_filter:
        suite = filter_suite_by_ids(suite, test_filter)
    total_run: int = suite.countTestCases()
    if total_run == 0:
        return 0, 0, ""
    stream = io.StringIO()
    runner = unittest.TextTestRunner(
        stream=stream,
        verbosity=1,
        resultclass=lambda s, d, v: _LiveProgressTestResult(s, d, v, total_run),
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = runner.run(suite)
    failed_count: int = len(result.failures) + len(result.errors)
    diag: str = _format_suite_diagnostics(
        suite_label, total_run, failed_count, stream.getvalue(), caught
    )
    return total_run, failed_count, diag
def run_node_tests(
    tests_dir: str,
    suite_label: str,
    runner_fn: Callable = subprocess.run,
    v8_cov_dir: Optional[str] = None,
) -> Tuple[int, int, str]:
    """Exécute les fichiers *.test.js via node --test avec couverture V8."""
    if not os.path.isdir(tests_dir):
        return 0, 0, ""
    js_files: List[str] = sorted(
        os.path.join(tests_dir, f)
        for f in os.listdir(tests_dir)
        if f.endswith(".test.js")
    )
    if not js_files:
        return 0, 0, ""
    node_bin: Optional[str] = find_node_binary(Path(tests_dir))
    if not node_bin:
        return 0, 0, ""
    env = dict(os.environ)
    if v8_cov_dir:
        env["NODE_V8_COVERAGE"] = v8_cov_dir
    proc = runner_fn(
        [node_bin, "--test", *js_files],
        capture_output=True, text=True, env=env, check=False,
    )
    output: str = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    if proc.returncode != 0:
        return len(js_files), 1, f"=== ÉCHECS {suite_label} ===\n{output}"
    return len(js_files), 0, ""
