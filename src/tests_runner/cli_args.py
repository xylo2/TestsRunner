# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Analyse CLI, relance .venv et exécution de la couverture combinée."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, Callable, Dict, List, Optional, Tuple

from tests_runner.coverage_combiner import build_combined_coverage_report
from tests_runner.env_discovery import resolve_scan_dirs


def resolve_caller_file_path(
    raw_path: Optional[str],
    project_root: str = "",
    default_suffix: str = "",
) -> Optional[str]:
    """Résout un chemin fourni ou génère <projet><default_suffix> si vide."""
    if raw_path is None:
        return None
    if raw_path == "":
        proj_name: str = Path(os.path.abspath(project_root)).name or "project"
        return os.path.abspath(
            os.path.join(os.getcwd(), f"{proj_name}{default_suffix}")
        )
    return os.path.abspath(os.path.join(os.getcwd(), raw_path))


def _strip_forwarded_path_args(argv: List[str]) -> List[str]:
    """Retire les options de chemins résolus avant relance dans .venv."""
    opts = {
        "--console-log",
        "--console-log-file",
        "--report-file",
        "--coverage-file",
        "--coverage-pct-file",
    }
    cleaned: List[str] = []
    skip_next: bool = False
    for tok in argv:
        if skip_next:
            skip_next = False
            continue
        if tok in opts:
            skip_next = True
            continue
        if any(tok.startswith(f"{opt}=") for opt in opts):
            continue
        cleaned.append(tok)
    return cleaned


def resolve_cli_outputs(
    args: Any, project_root: str
) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """Résout les chemins de sortie CLI relatifs au dossier appelant."""
    return (
        resolve_caller_file_path(args.console_log_file, project_root, "_tests.log"),
        resolve_caller_file_path(args.report_file, project_root, "_report.txt"),
        resolve_caller_file_path(args.coverage_file, project_root, "_coverage.txt"),
        resolve_caller_file_path(
            args.coverage_pct_file, project_root, "_coverage_pct.txt"
        ),
    )


def relaunch_in_venv(
    venv_py: str,
    raw_argv: List[str],
    project_root: str,
    out_paths: Tuple[Optional[str], Optional[str], Optional[str], Optional[str]],
) -> int:
    """Relance la commande CLI dans le .venv avec les chemins résolus."""
    env = {
        **os.environ,
        "TESTS_RUNNER_VENV_ACTIVE": "1",
        "PYTHONUNBUFFERED": "1",
    }
    cmd = [
        venv_py,
        "-u",
        os.path.abspath(sys.argv[0]),
        *_strip_forwarded_path_args(raw_argv),
    ]
    flags = (
        "--console-log-file",
        "--report-file",
        "--coverage-file",
        "--coverage-pct-file",
    )
    for flag, val in zip(flags, out_paths):
        if val:
            cmd.extend([flag, val])
    return subprocess.run(cmd, cwd=project_root, env=env, check=False).returncode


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
    parser.add_argument("--report-file", nargs="?", const="", default=None)
    parser.add_argument("--coverage-file", nargs="?", const="", default=None)
    parser.add_argument("--coverage-pct-file", nargs="?", const="", default=None)
    parser.add_argument(
        "--console-log",
        "--console-log-file",
        dest="console_log_file",
        nargs="?",
        const="",
        default=None,
    )
    parser.add_argument("--failed-tests", type=str, default="")
    parser.add_argument("--min-coverage", type=float, default=None)
    return parser.parse_args(raw_argv)


def _record_coverage_outcome(
    rate: float,
    coverage_pct_file: Optional[str],
    min_coverage: Optional[float],
    has_filter: bool,
    audit_errors: List[str],
    stages: Optional[Any],
) -> None:
    """Écrit le pourcentage brut, met à jour StageTracker et vérifie le seuil."""
    if coverage_pct_file:
        Path(coverage_pct_file).write_text(
            f"{rate:.1f}%", encoding="utf-8", newline="\n"
        )
    if stages is not None:
        stages.record_coverage(rate, None if has_filter else min_coverage)
    if min_coverage is not None and not has_filter and rate < min_coverage:
        audit_errors.append(
            f"Couverture insuffisante : {rate:.1f}% < {min_coverage:.1f}%"
        )


def run_suites_with_coverage(
    project_root: str,
    config: Dict[str, Any],
    execute_fn: Callable[..., Tuple[int, int, List[str]]],
    coverage_file: Optional[str],
    coverage_pct_file: Optional[str],
    min_coverage: Optional[float],
    has_filter: bool,
    audit_errors: List[str],
    stages: Optional[Any] = None,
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
            scan_dirs, project_root, None, v8_dir, out_cov, cov_data=cov.get_data()
        )
    _record_coverage_outcome(
        rate, coverage_pct_file, min_coverage, has_filter, audit_errors, stages
    )
    return total_tests, total_failed, blocks
