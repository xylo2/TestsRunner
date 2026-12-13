# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Collecte des états par étape et exécution orchestrée des suites."""

from typing import Any, Callable, Dict, List, Optional, Tuple

from tests_runner.diagnostic_compact import format_stage_line
from tests_runner.e2e_runner import run_e2e_suite
from tests_runner.env_discovery import (
    discover_project_suites,
    resolve_scan_dirs,
)
from tests_runner.suite_delegates import run_node_tests, run_unittest_suite
from tests_runner.syntax_checker import (
    check_node_syntax,
    check_python_syntax,
    has_node_test_files,
)


class StageTracker:
    """Enregistre l'état (ok, non exécutés, ko) de chaque étape."""

    def __init__(self) -> None:
        """Initialise la liste ordonnée des lignes d'état."""
        self.lines: List[str] = []

    def reset(self) -> None:
        """Vide les lignes accumulées avant un nouveau cycle."""
        self.lines = []

    def add(self, label: str, status: str, detail: str = "") -> None:
        """Ajoute une ligne d'état formatée."""
        self.lines.append(format_stage_line(label, status, detail))

    def record_outcome(
        self,
        label: str,
        run_cnt: int,
        fail_cnt: int,
        diag: str = "",
        allow_skipped: bool = False,
    ) -> None:
        """Classe le résultat d'une étape en ok, non exécutés ou ko."""
        if allow_skipped and run_cnt == 0 and fail_cnt == 0:
            self.add(label, "non exécutés")
        elif fail_cnt > 0:
            self.add(label, "ko", diag)
        else:
            self.add(label, "ok")

    def mark_audit_only(self, suite_labels: List[str]) -> None:
        """Marque toutes les étapes de test comme non exécutées."""
        prefixes = (
            "tests sur la syntaxe des fichiers .py",
            "tests python",
            "tests sur la syntaxe node",
            "tests node",
        )
        for label in suite_labels:
            for pfx in prefixes:
                self.add(f"{pfx} ({label})", "non exécutés")
        self.add("tests e2e", "non exécutés")
def _run_python_stage(
    runner: Any,
    label: str,
    tests_dir: str,
    top_dir: str,
    scan_dirs: List[str],
    cov_data_file: Optional[str],
    cov_sources: Optional[List[str]],
    py_runner: Callable[..., Tuple[int, int, str]],
) -> Tuple[int, int, str]:
    """Vérifie la syntaxe Python puis exécute la suite unittest."""
    _, py_errs = check_python_syntax(
        [*scan_dirs, tests_dir],
        runner.project_root,
    )
    syn_lbl = f"tests sur la syntaxe des fichiers .py ({label})"
    py_lbl = f"tests python ({label})"
    if py_errs:
        runner.failed_names.append(f"[{label}] syntaxe Python")
        detail = "\n".join(f"  - {err}" for err in py_errs)
        runner.stages.add(syn_lbl, "ko", detail)
        runner.stages.add(py_lbl, "non exécutés")
        hdr = f"=== SYNTAXE PYTHON KO {label} ({len(py_errs)}) ==="
        return 1, 1, f"{hdr}\n{detail}"
    runner.stages.add(syn_lbl, "ok")
    fail_warn = bool(runner.config.get("fail_on_warnings", False))
    run_cnt, fail_cnt, diag = py_runner(
        tests_dir,
        top_dir,
        label,
        test_filter=runner.failed_tests or None,
        cov_data_file=cov_data_file,
        cov_sources=cov_sources,
        failed_collector=runner.failed_names,
    )
    if fail_warn and fail_cnt == 0 and "=== WARNINGS " in diag:
        fail_cnt += 1
    runner.stages.record_outcome(
        py_lbl,
        run_cnt,
        fail_cnt,
        diag=diag,
        allow_skipped=True,
    )
    return run_cnt, fail_cnt, diag
def _run_node_stage(
    runner: Any,
    label: str,
    tests_dir: str,
    scan_dirs: List[str],
    v8_cov_dir: Optional[str],
    node_checker: Callable[..., Tuple[int, List[str]]],
    node_runner: Callable[..., Tuple[int, int, str]],
) -> Tuple[int, int, str]:
    """Vérifie la syntaxe Node.js puis exécute les tests *.test.js."""
    syn_lbl = f"tests sur la syntaxe node ({label})"
    js_st = f"tests node ({label})"
    if not has_node_test_files(tests_dir):
        runner.stages.add(syn_lbl, "non exécutés")
        runner.stages.add(js_st, "non exécutés")
        return 0, 0, ""
    js_label = f"{label} (JS)"
    _, js_errs = node_checker([*scan_dirs, tests_dir], runner.project_root)
    if js_errs:
        runner.failed_names.append(f"[{js_label}] syntaxe Node.js")
        detail = "\n".join(f"  - {err}" for err in js_errs)
        runner.stages.add(syn_lbl, "ko", detail)
        runner.stages.add(js_st, "non exécutés")
        hdr = f"=== SYNTAXE NODE KO {js_label} ({len(js_errs)}) ==="
        return 1, 1, f"{hdr}\n{detail}"
    runner.stages.add(syn_lbl, "ok")
    run_cnt, fail_cnt, diag = node_runner(
        tests_dir,
        js_label,
        v8_cov_dir=v8_cov_dir,
        test_filter=runner.failed_tests or None,
        failed_collector=runner.failed_names,
    )
    runner.stages.record_outcome(js_st, run_cnt, fail_cnt, diag=diag)
    return run_cnt, fail_cnt, diag


def execute_all_suites(
    runner: Any,
    v8_cov_dir: Optional[str] = None,
    cov_data_file: Optional[str] = None,
    cov_sources: Optional[List[str]] = None,
    py_runner: Callable[..., Tuple[int, int, str]] = run_unittest_suite,
    node_checker: Callable[..., Tuple[int, List[str]]] = check_node_syntax,
    node_runner: Callable[..., Tuple[int, int, str]] = run_node_tests,
) -> Tuple[int, int, List[str]]:
    """Exécute toutes les suites Python, Node.js et E2E."""
    total_tests = 0
    total_failed = 0
    blocks: List[str] = []
    scan_dirs = resolve_scan_dirs(runner.project_root, runner.config)
    for label, tests_dir, top_dir in discover_project_suites(
        runner.project_root,
        runner.config,
    ):
        r_cnt, f_cnt, diag = _run_python_stage(
            runner, label, tests_dir, top_dir, scan_dirs,
            cov_data_file, cov_sources, py_runner,
        )
        if diag:
            blocks.append(diag)
        j_cnt, j_fail, j_diag = _run_node_stage(
            runner, label, tests_dir, scan_dirs,
            v8_cov_dir, node_checker, node_runner,
        )
        if j_diag:
            blocks.append(j_diag)
        total_tests += r_cnt + j_cnt
        total_failed += f_cnt + j_fail
    if runner.run_e2e and total_failed == 0:
        e_cnt, e_fail, e_diag = run_e2e_suite(
            runner.project_root,
            strict=runner.e2e_strict,
            failed_collector=runner.failed_names,
        )
        total_tests += e_cnt
        total_failed += e_fail
        if e_diag:
            blocks.append(e_diag)
        runner.stages.record_outcome(
            "tests e2e", e_cnt, e_fail, diag=e_diag, allow_skipped=True
        )
    else:
        runner.stages.add("tests e2e", "non exécutés")
    return total_tests, total_failed, blocks
