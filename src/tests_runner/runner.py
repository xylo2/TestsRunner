# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Orchestrateur du lanceur de tests, audit qualité IA et couverture."""

import os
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
from tests_runner.diagnostic_compact import (
    append_audit_blocks,
    emit_runner_report,
    resolve_caller_log_path,
)
from tests_runner.display_formatter import format_failure_summary
from tests_runner.e2e_hooks import get_suite_e2e_hooks
from tests_runner.env_discovery import (
    copy_to_clipboard,
    discover_project_suites,
    resolve_venv_python,
)
from tests_runner.github_ci_logs import fetch_latest_failed_ci_logs
from tests_runner.stage_tracker import (
    ExecutionContext,
    StageTracker,
    execute_all_suites,
)
from tests_runner.suite_delegates import run_node_tests, run_unittest_suite
from tests_runner.suite_helpers import truncate_diagnostic
from tests_runner.syntax_checker import check_node_syntax


def _ensure_utf8_console() -> None:
    """Force l'encodage UTF-8 sur stdout et stderr (Windows cp1252)."""
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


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
        no_format: bool = False,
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
        self.stages = StageTracker()
        self.auto_fix = auto_fix
        self.audit_only = audit_only
        self.skip_audit = skip_audit
        self.run_e2e = run_e2e or e2e_strict
        self.e2e_strict = e2e_strict
        self.no_format = no_format
        self.clipboard_fn = clipboard_fn or copy_to_clipboard
        self.config: Dict[str, Any] = load_project_config(self.project_root)
        cfg_min = self.config.get("min_coverage")
        if min_coverage is not None:
            self.min_coverage: Optional[float] = min_coverage
        elif cfg_min is not None:
            self.min_coverage = float(cfg_min)
        else:
            self.min_coverage = None

    @property
    def execution_context(self) -> ExecutionContext:
        """Construit le contrat typé transmis aux étapes d'exécution."""
        return ExecutionContext(
            project_root=self.project_root,
            config=self.config,
            stages=self.stages,
            failed_names=self.failed_names,
            failed_tests=self.failed_tests,
            run_e2e=self.run_e2e,
            e2e_strict=self.e2e_strict,
        )

    def _execute_suites(
        self,
        v8_cov_dir: Optional[str] = None,
        cov_data_file: Optional[str] = None,
        cov_sources: Optional[List[str]] = None,
    ) -> Tuple[int, int, List[str]]:
        """Délègue l'exécution des suites Python, Node.js et E2E."""
        return execute_all_suites(
            self.execution_context,
            v8_cov_dir=v8_cov_dir,
            cov_data_file=cov_data_file,
            cov_sources=cov_sources,
            py_runner=run_unittest_suite,
            node_checker=check_node_syntax,
            node_runner=run_node_tests,
        )

    def _run_audits_phase(self) -> Tuple[List[str], List[str], List[str]]:
        """Exécute les audits préalables sauf si --skip-audit est actif."""
        if self.skip_audit:
            return [], [], []
        return run_project_audits(
            self.project_root,
            self.config,
            self.auto_fix,
            check_only=self.audit_only,
            allow_format=not self.no_format,
        )

    def _run_suites_phase(self, audit_errors: List[str]) -> Tuple[int, int, List[str]]:
        """Exécute les suites selon le mode (audit seul, couverture ou direct)."""
        if self.audit_only:
            suites = discover_project_suites(self.project_root, self.config)
            hooks = list(get_suite_e2e_hooks(self.config).keys())
            self.stages.mark_audit_only(
                [label for label, _, _ in suites], hook_labels=hooks
            )
            return 0, 0, []
        if self.coverage_file or self.coverage_pct_file:
            return run_suites_with_coverage(
                self.project_root,
                self.config,
                self._execute_suites,
                self.coverage_file,
                self.coverage_pct_file,
                self.min_coverage,
                bool(self.failed_tests),
                audit_errors,
            )
        return self._execute_suites()

    def _run_inner(self) -> int:
        """Exécute audits, suites et bilan à l'intérieur de la session."""
        self.stages.reset()
        audit_errors, audit_warnings, repaired_files = self._run_audits_phase()
        total_tests, total_failed, blocks = self._run_suites_phase(audit_errors)
        if (
            not self.audit_only
            and not self.skip_audit
            and bool(self.config.get("audit_test_quality", True))
            and bool(self.config.get("fail_on_weak_tests", True))
            and not audit_warnings
            and total_tests == 0
        ):
            audit_errors.append("Aucun test exécuté (0 test découvert)")
        append_audit_blocks(audit_errors, audit_warnings, blocks, config=self.config)
        return emit_runner_report(
            total_tests,
            total_failed,
            audit_errors,
            repaired_files,
            blocks,
            format_failure_summary(self.failed_names),
            self.console_log_file,
            self.report_file,
            self.use_clipboard,
            self.clipboard_fn,
            truncate_diagnostic,
            stage_lines=self.stages.lines,
        )

    def run(self) -> int:
        """Exécute le cycle complet et retourne 0 si succès, 1 sinon."""
        with ConsoleLogSession(self.console_log_file):
            return self._run_inner()


def _strip_console_log_args(argv: List[str]) -> List[str]:
    """Retire les options --console-log(-file) existantes avant relance."""
    cleaned: List[str] = []
    skip_next: bool = False
    for tok in argv:
        if skip_next:
            skip_next = False
            continue
        if tok in ("--console-log", "--console-log-file"):
            skip_next = True
            continue
        if tok.startswith(("--console-log=", "--console-log-file=")):
            continue
        cleaned.append(tok)
    return cleaned


def run_cli(project_root: str, argv: Optional[List[str]] = None) -> int:
    """Analyse les arguments CLI et exécute ClipboardTestRunner."""
    _ensure_utf8_console()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    args = parse_cli_args(raw_argv)
    if args.ci_logs:
        rc_ci, summary_ci = fetch_latest_failed_ci_logs(project_root)
        print(summary_ci, flush=True)
        if not args.no_clipboard:
            copy_to_clipboard(summary_ci)
        return rc_ci
    console_log = resolve_caller_log_path(args.console_log_file)
    venv_py = resolve_venv_python(os.path.abspath(project_root))
    if venv_py and not os.environ.get("TESTS_RUNNER_VENV_ACTIVE"):
        env = {**os.environ, "TESTS_RUNNER_VENV_ACTIVE": "1"}
        forwarded: List[str] = _strip_console_log_args(raw_argv)
        cmd = [venv_py, os.path.abspath(sys.argv[0]), *forwarded]
        if console_log:
            cmd.extend(["--console-log-file", console_log])
        proc = subprocess.run(cmd, cwd=project_root, env=env, check=False)
        return proc.returncode
    return ClipboardTestRunner(
        project_root=project_root,
        use_clipboard=not args.no_clipboard,
        report_file=args.report_file,
        coverage_file=args.coverage_file,
        coverage_pct_file=args.coverage_pct_file,
        console_log_file=console_log,
        failed_tests=parse_failed_tests_arg(args.failed_tests),
        min_coverage=args.min_coverage,
        auto_fix=args.fix,
        audit_only=args.audit_only,
        skip_audit=args.skip_audit,
        run_e2e=args.e2e,
        e2e_strict=args.e2e_strict,
        no_format=args.no_format,
    ).run()


def main() -> int:
    """Point d'entrée console script installé via pyproject.toml."""
    return run_cli(project_root=os.getcwd(), argv=sys.argv[1:])
