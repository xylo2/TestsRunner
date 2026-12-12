# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Orchestrateur du lanceur de tests, audit qualité IA et couverture."""

import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Callable, Dict, List, Optional, Tuple

from tests_runner.audit_runner import run_project_audits
from tests_runner.cli_args import parse_cli_args, run_suites_with_coverage
from tests_runner.config_loader import (
    load_project_config,
    parse_failed_tests_arg,
)
from tests_runner.console_tee import ConsoleLogSession
from tests_runner.display_formatter import format_failure_summary
from tests_runner.e2e_runner import run_e2e_suite
from tests_runner.env_discovery import (
    copy_to_clipboard,
    discover_project_suites,
    resolve_venv_python,
)
from tests_runner.suite_delegates import run_node_tests, run_unittest_suite
from tests_runner.suite_helpers import truncate_diagnostic


class ClipboardTestRunner:
    """Exécute la réparation d'URLs, les audits et les suites de tests."""

    def __init__(
        self,
        project_root: str,
        use_clipboard: bool = True,
        report_file: Optional[str] = None,
        coverage_file: Optional[str] = None,
        coverage_pct_file: Optional[str] = None,
        console_log_file: Optional[str] = None,
        failed_tests: Optional[List[str]] = None,
        min_coverage: Optional[float] = None,
        auto_fix: bool = False,
        audit_only: bool = False,
        skip_audit: bool = False,
        run_e2e: bool = False,
        e2e_strict: bool = False,
        clipboard_fn: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Initialise le lanceur pour le répertoire projet donné."""
        self.project_root = os.path.abspath(project_root)
        self.use_clipboard = use_clipboard
        self.report_file = report_file
        self.coverage_file = coverage_file
        self.coverage_pct_file = coverage_pct_file
        self.console_log_file = console_log_file
        self.failed_tests: List[str] = failed_tests or []
        self.failed_names: List[str] = []
        self.auto_fix, self.audit_only = auto_fix, audit_only
        self.skip_audit = skip_audit
        self.run_e2e = run_e2e or e2e_strict
        self.e2e_strict = e2e_strict
        self.clipboard_fn = clipboard_fn or copy_to_clipboard
        self.config: Dict[str, Any] = load_project_config(self.project_root)
        cfg_min = self.config.get("min_coverage")
        self.min_coverage: Optional[float] = (
            min_coverage
            if min_coverage is not None
            else (float(cfg_min) if cfg_min is not None else None)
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
        fail_warn = bool(self.config.get("fail_on_warnings", False))
        active_filter = self.failed_tests or None
        blocks: List[str] = []
        run_cnt, fail_cnt, diag = run_unittest_suite(
            tests_dir, top_dir, label,
            test_filter=active_filter,
            cov_data_file=cov_data_file,
            cov_sources=cov_sources,
            failed_collector=self.failed_names,
        )
        if diag:
            blocks.append(diag)
            if fail_warn and fail_cnt == 0 and "=== WARNINGS " in diag:
                fail_cnt += 1
        js_cnt, js_fail, js_diag = run_node_tests(
            tests_dir, f"{label} (JS)",
            v8_cov_dir=v8_cov_dir,
            test_filter=active_filter,
            failed_collector=self.failed_names,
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
        """Exécute toutes les suites Python, Node.js et E2E."""
        total_tests, total_failed, blocks = 0, 0, []
        suites = discover_project_suites(self.project_root, self.config)
        for label, tests_dir, top_dir in suites:
            r_cnt, f_cnt, s_blocks = self._run_suite_pair(
                label, tests_dir, top_dir,
                v8_cov_dir, cov_data_file, cov_sources,
            )
            total_tests += r_cnt
            total_failed += f_cnt
            blocks.extend(s_blocks)
        if self.run_e2e and total_failed == 0:
            e_cnt, e_fail, e_diag = run_e2e_suite(
                self.project_root,
                strict=self.e2e_strict,
                failed_collector=self.failed_names,
            )
            total_tests += e_cnt
            total_failed += e_fail
            if e_diag:
                blocks.append(e_diag)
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
        fail_summary = format_failure_summary(self.failed_names)
        if fail_summary:
            print(fail_summary, flush=True)
        has_errors = total_failed > 0 or bool(audit_errors)
        cnt = len(repaired_files)
        fix_note = f" ({cnt} fichier(s) URL/SVG réparé(s))" if cnt else ""
        if has_errors:
            summary = (
                f"ÉCHEC ({total_failed}/{total_tests} tests KO, "
                f"{len(audit_errors)} erreurs qualité){fix_note}\n\n"
            )
            report = truncate_diagnostic(summary + "\n\n".join(blocks))
        else:
            report = (
                f"SUCCÈS : {total_tests} test(s) exécuté(s), "
                f"0 erreur qualité{fix_note}."
            )
        print(report, flush=True)
        if self.report_file:
            Path(self.report_file).write_text(
                report, encoding="utf-8", newline="\n"
            )
        if self.use_clipboard and has_errors:
            self.clipboard_fn(report)
        return 1 if has_errors else 0

    def _run_inner(self) -> int:
        """Exécute audits, suites et bilan à l'intérieur de la session."""
        if self.skip_audit:
            audit_errors, audit_warnings, repaired_files = [], [], []
        else:
            audit_errors, audit_warnings, repaired_files = run_project_audits(
                self.project_root, self.config,
                self.auto_fix, check_only=self.audit_only,
            )
        if self.audit_only:
            total_tests, total_failed, blocks = 0, 0, []
        elif self.coverage_file or self.coverage_pct_file:
            total_tests, total_failed, blocks = run_suites_with_coverage(
                self.project_root, self.config, self._execute_suites,
                self.coverage_file, self.coverage_pct_file,
                self.min_coverage, bool(self.failed_tests), audit_errors,
            )
        else:
            total_tests, total_failed, blocks = self._execute_suites()
        if (
            not self.audit_only
            and not self.skip_audit
            and bool(self.config.get("audit_test_quality", True))
            and bool(self.config.get("fail_on_weak_tests", True))
            and not audit_warnings
            and total_tests == 0
        ):
            audit_errors.append("Aucun test exécuté (0 test découvert)")
        if audit_errors:
            err_lines = [f"  - {err}" for err in audit_errors]
            blocks.append("=== ERREURS QUALITÉ CODE ===\n" + "\n".join(err_lines))
        if audit_warnings:
            warn_lines = [f"  - {warn}" for warn in audit_warnings]
            hdr_w = "=== AVERTISSEMENTS TAILLE ===\n"
            blocks.append(hdr_w + "\n".join(warn_lines))
        return self._emit_and_finish(
            total_tests, total_failed, audit_errors, repaired_files, blocks
        )

    def run(self) -> int:
        """Exécute le cycle complet et retourne 0 si succès, 1 sinon."""
        with ConsoleLogSession(self.console_log_file):
            return self._run_inner()

def run_cli(project_root: str, argv: Optional[List[str]] = None) -> int:
    """Analyse les arguments CLI et exécute ClipboardTestRunner."""
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    venv_py = resolve_venv_python(os.path.abspath(project_root))
    if venv_py and not os.environ.get("TESTS_RUNNER_VENV_ACTIVE"):
        env = {**os.environ, "TESTS_RUNNER_VENV_ACTIVE": "1"}
        cmd = [venv_py, os.path.abspath(sys.argv[0]), *raw_argv]
        return subprocess.run(cmd, cwd=project_root, env=env, check=False).returncode
    args = parse_cli_args(raw_argv)
    return ClipboardTestRunner(
        project_root=project_root,
        use_clipboard=not args.no_clipboard,
        report_file=args.report_file,
        coverage_file=args.coverage_file,
        coverage_pct_file=args.coverage_pct_file,
        console_log_file=args.console_log_file,
        failed_tests=parse_failed_tests_arg(args.failed_tests),
        min_coverage=args.min_coverage,
        auto_fix=args.fix,
        audit_only=args.audit_only,
        skip_audit=args.skip_audit,
        run_e2e=args.e2e,
        e2e_strict=args.e2e_strict,
    ).run()

def main() -> int:
    """Point d'entrée console script installé via pyproject.toml."""
    return run_cli(project_root=os.getcwd(), argv=sys.argv[1:])
