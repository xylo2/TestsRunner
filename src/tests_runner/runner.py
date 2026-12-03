# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Orchestrateur du lanceur de tests, audit qualité IA et couverture."""

import argparse
import os
from pathlib import Path
import sys
import trace
from typing import Any, Callable, Dict, List, Optional, Tuple

from tests_runner.code_rules import check_directory_rules
from tests_runner.code_size_checker import check_directory_sizes
from tests_runner.config_loader import load_project_config, parse_failed_tests_arg
from tests_runner.coverage_report import CoverageReporter
from tests_runner.suite_executor import run_node_tests, run_unittest_suite, truncate_diagnostic
from tests_runner.url_fixer import repair_project_urls


def _copy_to_clipboard(text: str) -> None:
    """Copie text dans le presse-papier système via tkinter."""
    try:
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
        root.destroy()
    except Exception:
        pass


class ClipboardTestRunner:
    """Exécute la réparation d'URLs, les audits qualité et les suites de tests."""

    def __init__(
        self,
        project_root: str,
        use_clipboard: bool = True,
        report_file: Optional[str] = None,
        coverage_file: Optional[str] = None,
        failed_tests: Optional[List[str]] = None,
        min_coverage: Optional[float] = None,
        clipboard_fn: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Initialise le lanceur pour le répertoire projet donné."""
        self.project_root: str = os.path.abspath(project_root)
        self.use_clipboard: bool = use_clipboard
        self.report_file: Optional[str] = report_file
        self.coverage_file: Optional[str] = coverage_file
        self.failed_tests: List[str] = failed_tests or []
        self.clipboard_fn: Callable[[str], None] = clipboard_fn or _copy_to_clipboard
        self.config: Dict[str, Any] = load_project_config(self.project_root)
        cfg_min = self.config.get("min_coverage")
        self.min_coverage: Optional[float] = (
            min_coverage if min_coverage is not None else (float(cfg_min) if cfg_min is not None else None)
        )

    def _resolve_scan_dirs(self) -> List[str]:
        """Retourne la liste des répertoires sources à auditer et mesurer."""
        configured = self.config.get("source_dirs")
        if isinstance(configured, list) and configured:
            return [os.path.join(self.project_root, d) for d in configured if os.path.isdir(os.path.join(self.project_root, d))]
        src_dir: str = os.path.join(self.project_root, "src")
        return [src_dir] if os.path.isdir(src_dir) else [self.project_root]

    def _discover_suites(self) -> List[Tuple[str, str, str]]:
        """Retourne la liste (label, tests_dir, top_level_dir) à exécuter."""
        configured = self.config.get("suites")
        suites: List[Tuple[str, str, str]] = []
        if isinstance(configured, list) and configured:
            for sub in configured:
                tests_dir: str = os.path.join(self.project_root, sub, "tests")
                if os.path.isdir(tests_dir):
                    suites.append((sub, tests_dir, self.project_root))
            return suites
        src_dir: str = os.path.join(self.project_root, "src")
        if os.path.isdir(src_dir) and src_dir not in sys.path:
            sys.path.insert(0, src_dir)
        root_tests: str = os.path.join(self.project_root, "tests")
        if os.path.isdir(root_tests):
            suites.append((os.path.basename(self.project_root), root_tests, self.project_root))
        return suites

    def _run_audits(self) -> Tuple[List[str], List[str], List[str]]:
        """Exécute la réparation d'URLs/SVG, les règles SPDX/docstrings et les tailles."""
        url_results: Dict[str, int] = repair_project_urls(
            Path(self.project_root),
            extra_excluded_dirs=self.config.get("extra_excluded_dirs", []),
            extra_artifacts=self.config.get("temp_artifacts", []),
            extra_domains=self.config.get("canonical_domains", {}),
        )
        repaired_files: List[str] = sorted(k for k, v in url_results.items() if v)
        all_errors: List[str] = []
        all_warnings: List[str] = []
        require_spdx: bool = bool(self.config.get("require_spdx", True))
        max_file: int = int(self.config.get("max_file_lines", 250))
        warn_func: int = int(self.config.get("warn_function_lines", 35))
        max_func: int = int(self.config.get("max_function_lines", 50))
        for scan_root in self._resolve_scan_dirs():
            all_errors.extend(check_directory_rules(scan_root, require_spdx=require_spdx))
            f_errs, f_warns, fn_errs = check_directory_sizes(
                scan_root, max_file_lines=max_file, warn_func_lines=warn_func, max_func_lines=max_func
            )
            all_errors.extend(f_errs + fn_errs)
            all_warnings.extend(f_warns)
        return all_errors, all_warnings, repaired_files

    def _execute_suites(self) -> Tuple[int, int, List[str]]:
        """Exécute toutes les suites Python et Node.js découvertes."""
        total_tests: int = 0
        total_failed: int = 0
        blocks: List[str] = []
        fail_warn: bool = bool(self.config.get("fail_on_warnings", False))
        for label, tests_dir, top_dir in self._discover_suites():
            run_cnt, fail_cnt, diag = run_unittest_suite(tests_dir, top_dir, label, test_filter=self.failed_tests or None)
            total_tests += run_cnt
            total_failed += fail_cnt
            if diag:
                blocks.append(diag)
                if fail_warn and fail_cnt == 0 and "=== WARNINGS " in diag:
                    total_failed += 1
            if not self.failed_tests:
                js_cnt, js_fail, js_diag = run_node_tests(tests_dir, f"{label} (JS)")
                total_tests += js_cnt
                total_failed += js_fail
                if js_diag:
                    blocks.append(js_diag)
        return total_tests, total_failed, blocks

    def _emit_and_finish(
        self, total_tests: int, total_failed: int, audit_errors: List[str], repaired_files: List[str], blocks: List[str]
    ) -> int:
        """Formate le rapport final, l'enregistre et retourne le code de sortie."""
        has_errors: bool = total_failed > 0 or bool(audit_errors)
        fix_note: str = f" ({len(repaired_files)} fichier(s) URL/SVG réparé(s))" if repaired_files else ""
        if has_errors:
            summary: str = f"ÉCHEC ({total_failed}/{total_tests} tests KO, {len(audit_errors)} erreurs qualité){fix_note}\n\n"
            report: str = truncate_diagnostic(summary + "\n\n".join(blocks))
        else:
            report = f"SUCCÈS : {total_tests} test(s) exécuté(s), 0 erreur qualité{fix_note}."
        print(report)
        if self.report_file:
            Path(self.report_file).write_text(report, encoding="utf-8", newline="\n")
        if self.use_clipboard and has_errors:
            self.clipboard_fn(report)
        return 1 if has_errors else 0

    def run(self) -> int:
        """Exécute le cycle complet et retourne 0 si succès, 1 sinon."""
        audit_errors, audit_warnings, repaired_files = self._run_audits()
        if self.coverage_file:
            tracer = trace.Trace(count=1, trace=0)
            total_tests, total_failed, blocks = tracer.runfunc(self._execute_suites)
            reporter = CoverageReporter(self._resolve_scan_dirs(), self.project_root, tracer)
            cov_report, global_rate = reporter.format_report_with_rate()
            Path(self.coverage_file).write_text(cov_report, encoding="utf-8", newline="\n")
            if self.min_coverage is not None and not self.failed_tests and global_rate < self.min_coverage:
                audit_errors.append(f"Couverture insuffisante : {global_rate:.1f}% < {self.min_coverage:.1f}%")
        else:
            total_tests, total_failed, blocks = self._execute_suites()
        if audit_errors:
            blocks.append("=== ERREURS QUALITÉ CODE ===\n" + "\n".join(f"  - {e}" for e in audit_errors))
        if audit_warnings:
            blocks.append("=== AVERTISSEMENTS TAILLE ===\n" + "\n".join(f"  - {w}" for w in audit_warnings))
        return self._emit_and_finish(total_tests, total_failed, audit_errors, repaired_files, blocks)


def run_cli(project_root: str, argv: Optional[List[str]] = None) -> int:
    """Analyse les arguments CLI et exécute ClipboardTestRunner."""
    parser = argparse.ArgumentParser(description="Lanceur de tests et audit qualité IA")
    parser.add_argument("--no-clipboard", action="store_true", help="Désactive la copie presse-papier")
    parser.add_argument("--report-file", type=str, default=None, help="Chemin du rapport texte")
    parser.add_argument("--coverage-file", type=str, default=None, help="Chemin du rapport couverture")
    parser.add_argument("--failed-tests", type=str, default="", help="Liste des tests KO à relancer")
    parser.add_argument("--min-coverage", type=float, default=None, help="Seuil minimal de couverture (%)")
    args = parser.parse_args(argv)
    runner = ClipboardTestRunner(
        project_root=project_root,
        use_clipboard=not args.no_clipboard,
        report_file=args.report_file,
        coverage_file=args.coverage_file,
        failed_tests=parse_failed_tests_arg(args.failed_tests),
        min_coverage=args.min_coverage,
    )
    return runner.run()


def main() -> int:
    """Point d'entrée console script installé via pyproject.toml."""
    return run_cli(project_root=os.getcwd(), argv=sys.argv[1:])
