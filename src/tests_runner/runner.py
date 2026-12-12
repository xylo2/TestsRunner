# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Orchestrateur du lanceur de tests, audit qualité IA et couverture."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, Callable, Dict, List, Optional, Tuple

from tests_runner.audit_runner import run_project_audits
from tests_runner.config_loader import load_project_config, parse_failed_tests_arg
from tests_runner.coverage_combiner import build_combined_coverage_report
from tests_runner.env_discovery import (
    copy_to_clipboard,
    discover_project_suites,
    resolve_scan_dirs,
    resolve_venv_python,
)
from tests_runner.suite_executor import (
    run_node_tests,
    run_unittest_suite,
    truncate_diagnostic,
)


class ClipboardTestRunner:
    """Exécute la réparation d'URLs, les audits qualité et les suites de tests."""

    def __init__(
        self,
        project_root: str,
        use_clipboard: bool = True,
        report_file: Optional[str] = None,
        coverage_file: Optional[str] = None,
        coverage_pct_file: Optional[str] = None,
        failed_tests: Optional[List[str]] = None,
        min_coverage: Optional[float] = None,
        auto_fix: bool = False,
        audit_only: bool = False,
        skip_audit: bool = False,
        clipboard_fn: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Initialise le lanceur pour le répertoire projet donné."""
        self.project_root: str = os.path.abspath(project_root)
        self.use_clipboard: bool = use_clipboard
        self.report_file: Optional[str] = report_file
        self.coverage_file: Optional[str] = coverage_file
        self.coverage_pct_file: Optional[str] = coverage_pct_file
        self.failed_tests: List[str] = failed_tests or []
        self.auto_fix: bool = auto_fix
        self.audit_only: bool = audit_only
        self.skip_audit: bool = skip_audit
        self.clipboard_fn: Callable[[str], None] = clipboard_fn or copy_to_clipboard
        self.config: Dict[str, Any] = load_project_config(self.project_root)
        cfg_min = self.config.get("min_coverage")
        self.min_coverage: Optional[float] = (
            min_coverage
            if min_coverage is not None
            else (float(cfg_min) if cfg_min is not None else None)
        )
    def _run_audits(self) -> Tuple[List[str], List[str], List[str]]:
        """Exécute la réparation/contrôle d'URLs, SPDX, tailles et qualité."""
        return run_project_audits(
            self.project_root, self.config, self.auto_fix, check_only=self.audit_only
        )

    def _run_suite_pair(
        self,
        label: str,
        tests_dir: str,
        top_dir: str,
        v8_cov_dir: Optional[str],
        cov_data_file: Optional[str],
        cov_sources: Optional[List[str]],
    ) -> Tuple[int, int, List[str]]:
        """Exécute les tests Python et Node.js d'un répertoire de suite."""
        fail_warn: bool = bool(self.config.get("fail_on_warnings", False))
        active_filter: Optional[List[str]] = self.failed_tests or None
        blocks: List[str] = []
        run_cnt, fail_cnt, diag = run_unittest_suite(
            tests_dir, top_dir, label,
            test_filter=active_filter,
            cov_data_file=cov_data_file,
            cov_sources=cov_sources,
        )
        if diag:
            blocks.append(diag)
            if fail_warn and fail_cnt == 0 and "=== WARNINGS " in diag:
                fail_cnt += 1
        js_cnt, js_fail, js_diag = run_node_tests(
            tests_dir, f"{label} (JS)",
            v8_cov_dir=v8_cov_dir,
            test_filter=active_filter,
        )
        if js_diag:
            blocks.append(js_diag)
        return run_cnt + js_cnt, fail_cnt + js_fail, blocks

    def _execute_suites(
        self,
        v8_cov_dir: Optional[str] = None,
        cov_data_file: Optional[str] = None,
        cov_sources: Optional[List[str]] = None,
    ) -> Tuple[int, int, List[str]]:
        """Exécute toutes les suites Python (isolées) et Node.js découvertes."""
        total_tests, total_failed, blocks = 0, 0, []
        suites = discover_project_suites(self.project_root, self.config)
        for label, tests_dir, top_dir in suites:
            r_cnt, f_cnt, s_blocks = self._run_suite_pair(
                label, tests_dir, top_dir, v8_cov_dir, cov_data_file, cov_sources
            )
            total_tests += r_cnt
            total_failed += f_cnt
            blocks.extend(s_blocks)
        return total_tests, total_failed, blocks
    def _run_with_coverage(
        self, audit_errors: List[str]
    ) -> Tuple[int, int, List[str]]:
        """Exécute les suites isolées sous coverage.py puis fusionne."""
        import coverage  # type: ignore[import-not-found]
        scan_dirs: List[str] = resolve_scan_dirs(self.project_root, self.config)
        raw_sources: List[str] = scan_dirs or [self.project_root]
        sources: List[str] = []
        for scan_dir in raw_sources:
            sources.append(os.path.realpath(scan_dir))
        with tempfile.TemporaryDirectory(prefix="tests_runner_cov_") as cov_dir:
            cov_base: str = os.path.join(cov_dir, ".coverage")
            v8_dir: str = os.path.join(cov_dir, "v8")
            os.makedirs(v8_dir, exist_ok=True)
            total_tests, total_failed, blocks = self._execute_suites(
                v8_dir, cov_data_file=cov_base, cov_sources=sources
            )
            cov = coverage.Coverage(data_file=cov_base, config_file=False)
            cov.combine(data_paths=[cov_dir], strict=False)
            out_cov: str = self.coverage_file or os.path.join(cov_dir, "cov.txt")
            rate: float = build_combined_coverage_report(
                scan_dirs, self.project_root, None, v8_dir,
                out_cov, cov_data=cov.get_data(),
            )
        if self.coverage_pct_file:
            Path(self.coverage_pct_file).write_text(
                f"{rate:.1f}%", encoding="utf-8", newline="\n"
            )
        if (
            self.min_coverage is not None
            and not self.failed_tests
            and rate < self.min_coverage
        ):
            audit_errors.append(
                f"Couverture insuffisante : {rate:.1f}% < {self.min_coverage:.1f}%"
            )
        return total_tests, total_failed, blocks

    def _emit_and_finish(
        self,
        total_tests: int,
        total_failed: int,
        audit_errors: List[str],
        repaired_files: List[str],
        blocks: List[str],
    ) -> int:
        """Formate le rapport final, l'enregistre et retourne le code."""
        has_errors: bool = total_failed > 0 or bool(audit_errors)
        fix_note: str = ""
        if repaired_files:
            fix_note = f" ({len(repaired_files)} fichier(s) URL/SVG réparé(s))"
        if has_errors:
            summary: str = (
                f"ÉCHEC ({total_failed}/{total_tests} tests KO, "
                f"{len(audit_errors)} erreurs qualité){fix_note}\n\n"
            )
            report: str = truncate_diagnostic(summary + "\n\n".join(blocks))
        else:
            report = (
                f"SUCCÈS : {total_tests} test(s) exécuté(s), "
                f"0 erreur qualité{fix_note}."
            )
        print(report, flush=True)
        if self.report_file:
            Path(self.report_file).write_text(report, encoding="utf-8", newline="\n")
        if self.use_clipboard and has_errors:
            self.clipboard_fn(report)
        return 1 if has_errors else 0
    def run(self) -> int:
        """Exécute le cycle complet et retourne 0 si succès, 1 sinon."""
        if self.skip_audit:
            audit_errors, audit_warnings, repaired_files = [], [], []
        else:
            audit_errors, audit_warnings, repaired_files = self._run_audits()
        if self.audit_only:
            total_tests, total_failed, blocks = 0, 0, []
        elif self.coverage_file or self.coverage_pct_file:
            total_tests, total_failed, blocks = self._run_with_coverage(audit_errors)
        else:
            total_tests, total_failed, blocks = self._execute_suites()
        if audit_errors:
            err_lines: List[str] = []
            for err in audit_errors:
                err_lines.append(f"  - {err}")
            blocks.append("=== ERREURS QUALITÉ CODE ===\n" + "\n".join(err_lines))
        if audit_warnings:
            warn_lines: List[str] = []
            for warn in audit_warnings:
                warn_lines.append(f"  - {warn}")
            blocks.append("=== AVERTISSEMENTS TAILLE ===\n" + "\n".join(warn_lines))
        return self._emit_and_finish(
            total_tests, total_failed, audit_errors, repaired_files, blocks
        )


def run_cli(project_root: str, argv: Optional[List[str]] = None) -> int:
    """Analyse les arguments CLI et exécute ClipboardTestRunner."""
    raw_argv: List[str] = list(sys.argv[1:] if argv is None else argv)
    venv_py: Optional[str] = resolve_venv_python(os.path.abspath(project_root))
    if venv_py and not os.environ.get("TESTS_RUNNER_VENV_ACTIVE"):
        env = {**os.environ, "TESTS_RUNNER_VENV_ACTIVE": "1"}
        cmd: List[str] = [venv_py, os.path.abspath(sys.argv[0]), *raw_argv]
        return subprocess.run(cmd, cwd=project_root, env=env, check=False).returncode
    parser = argparse.ArgumentParser(description="Lanceur de tests et audit qualité IA")
    parser.add_argument("--no-clipboard", action="store_true")
    parser.add_argument("--fix", action="store_true")
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--skip-audit", action="store_true")
    parser.add_argument("--report-file", type=str, default=None)
    parser.add_argument("--coverage-file", type=str, default=None)
    parser.add_argument("--coverage-pct-file", type=str, default=None)
    parser.add_argument("--failed-tests", type=str, default="")
    parser.add_argument("--min-coverage", type=float, default=None)
    args = parser.parse_args(raw_argv)
    return ClipboardTestRunner(
        project_root=project_root,
        use_clipboard=not args.no_clipboard,
        report_file=args.report_file,
        coverage_file=args.coverage_file,
        coverage_pct_file=args.coverage_pct_file,
        failed_tests=parse_failed_tests_arg(args.failed_tests),
        min_coverage=args.min_coverage,
        auto_fix=args.fix,
        audit_only=args.audit_only,
        skip_audit=args.skip_audit,
    ).run()


def main() -> int:
    """Point d'entrée console script installé via pyproject.toml."""
    return run_cli(project_root=os.getcwd(), argv=sys.argv[1:])
