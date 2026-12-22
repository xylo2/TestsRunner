# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Analyse CLI et exécution de la couverture combinée."""

import argparse
import os
from pathlib import Path
import tempfile
from typing import Any, Callable, Dict, List, Optional, Tuple

from tests_runner.coverage_combiner import build_combined_coverage_report
from tests_runner.env_discovery import resolve_scan_dirs


def parse_cli_args(raw_argv: List[str]) -> argparse.Namespace:
    """Construit le parseur CLI et retourne les arguments analysés."""
    parser = argparse.ArgumentParser(description="Lanceur de tests et audit")
    parser.add_argument("--no-clipboard", action="store_true")
    parser.add_argument("--no-format", action="store_true")
    parser.add_argument("--ci-logs", action="store_true")
    parser.add_argument("--fix", action="store_true")
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--skip-audit", action="store_true")
    parser.add_argument("--e2e", action="store_true")
    parser.add_argument("--e2e-strict", action="store_true")
    parser.add_argument("--report-file", type=str, default=None)
    parser.add_argument("--coverage-file", type=str, default=None)
    parser.add_argument("--coverage-pct-file", type=str, default=None)
    parser.add_argument("--console-log-file", type=str, default=None)
    parser.add_argument("--failed-tests", type=str, default="")
    parser.add_argument("--min-coverage", type=float, default=None)
    return parser.parse_args(raw_argv)


def run_suites_with_coverage(
    project_root: str,
    config: Dict[str, Any],
    execute_fn: Callable[..., Tuple[int, int, List[str]]],
    coverage_file: Optional[str],
    coverage_pct_file: Optional[str],
    min_coverage: Optional[float],
    has_filter: bool,
    audit_errors: List[str],
) -> Tuple[int, int, List[str]]:
    """Exécute les suites isolées sous coverage.py puis fusionne."""
    import coverage  # type: ignore[import-not-found]

    scan_dirs = resolve_scan_dirs(project_root, config)
    sources = [os.path.realpath(d) for d in (scan_dirs or [project_root])]
    with tempfile.TemporaryDirectory(prefix="tests_runner_cov_") as cov_dir:
        cov_base = os.path.join(cov_dir, ".coverage")
        v8_dir = os.path.join(cov_dir, "v8")
        os.makedirs(v8_dir, exist_ok=True)
        total_tests, total_failed, blocks = execute_fn(
            v8_dir, cov_data_file=cov_base, cov_sources=sources
        )
        cov = coverage.Coverage(data_file=cov_base, config_file=False)
        cov.combine(data_paths=[cov_dir], strict=False)
        out_cov = coverage_file or os.path.join(cov_dir, "cov.txt")
        rate = build_combined_coverage_report(
            scan_dirs,
            project_root,
            None,
            v8_dir,
            out_cov,
            cov_data=cov.get_data(),
        )
    if coverage_pct_file:
        Path(coverage_pct_file).write_text(
            f"{rate:.1f}%", encoding="utf-8", newline="\n"
        )
    if min_coverage is not None and not has_filter and rate < min_coverage:
        msg = f"Couverture insuffisante : {rate:.1f}% < {min_coverage:.1f}%"
        audit_errors.append(msg)
    return total_tests, total_failed, blocks
