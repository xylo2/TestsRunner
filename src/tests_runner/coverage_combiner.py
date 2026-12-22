# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Fusion des rapports de couverture Python (coverage.py) et Node.js (V8)."""

from pathlib import Path
from typing import Any, List, Optional

from tests_runner.coverage_report import CoverageReporter
from tests_runner.node_coverage import parse_v8_coverage_dir


def build_combined_coverage_report(
    scan_dirs: List[str],
    project_root: str,
    tracer: Optional[Any],
    v8_dir: str,
    coverage_file: str,
    cov_data: Optional[Any] = None,
) -> float:
    """Écrit le rapport combiné Python/V8 et retourne le taux global."""
    js_rows, js_exec, js_hit = parse_v8_coverage_dir(v8_dir, project_root)
    reporter = CoverageReporter(
        scan_dirs, project_root, tracer=tracer, cov_data=cov_data
    )
    py_rows = reporter.collect_rows()
    cov_report, py_rate = reporter.format_report_with_rate()
    if js_rows:
        js_pct: float = (100.0 * js_hit / js_exec) if js_exec else 100.0
        js_block: str = "\n".join(
            [
                "\nCouverture Node.js (V8) :",
                "Fichier | Lignes | Couvertes | Taux | Manquantes",
                *js_rows,
                f"TOTAL JS | {js_exec} | {js_hit} | {js_pct:.1f}% | -",
            ]
        )
        cov_report = (cov_report + "\n" + js_block).strip()
    Path(coverage_file).write_text(cov_report, encoding="utf-8", newline="\n")
    py_exec: int = sum(r.executable for r in py_rows)
    py_hit: int = sum(r.covered for r in py_rows)
    tot_exec: int = py_exec + js_exec
    tot_hit: int = py_hit + js_hit
    return (100.0 * tot_hit / tot_exec) if tot_exec else py_rate
