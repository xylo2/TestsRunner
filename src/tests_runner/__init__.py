# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""
Package public tests_runner : exécution de suites unittest et Node.js,
mesure de couverture AST/trace et contrôles qualité pour dialogues IA.
"""

from tests_runner.code_formatter import format_python_dirs
from tests_runner.code_rules import check_directory_rules
from tests_runner.code_size_checker import check_directory_sizes
from tests_runner.coverage_report import CoverageReporter, CoverageRow
from tests_runner.github_ci_logs import fetch_latest_failed_ci_logs
from tests_runner.line_wrapper import (
    wrap_directory_long_lines,
    wrap_file_long_lines,
    wrap_js_long_lines,
    wrap_python_long_lines,
)
from tests_runner.playwright_diag import (
    attach_page_diagnostics,
    collect_page_dom_state,
    ensure_e2e_diagnostic,
    format_playwright_failure,
)
from tests_runner.runner import ClipboardTestRunner, parse_failed_tests_arg, run_cli
from tests_runner.suite_size_checker import (
    check_e2e_sizes,
    check_test_suite_sizes,
    measure_file_effective_lines,
)
from tests_runner.syntax_checker import (
    check_node_syntax,
    check_python_syntax,
    has_node_test_files,
)
from tests_runner.test_quality_checker import check_test_quality
from tests_runner.url_fixer import cleanup_temp_files, repair_project_urls

__version__: str = "0.1.0"

__all__ = [
    "__version__",
    "ClipboardTestRunner",
    "CoverageReporter",
    "CoverageRow",
    "attach_page_diagnostics",
    "check_directory_rules",
    "check_directory_sizes",
    "check_e2e_sizes",
    "check_node_syntax",
    "check_python_syntax",
    "check_test_quality",
    "check_test_suite_sizes",
    "cleanup_temp_files",
    "collect_page_dom_state",
    "ensure_e2e_diagnostic",
    "fetch_latest_failed_ci_logs",
    "format_playwright_failure",
    "format_python_dirs",
    "has_node_test_files",
    "measure_file_effective_lines",
    "parse_failed_tests_arg",
    "repair_project_urls",
    "run_cli",
    "wrap_directory_long_lines",
    "wrap_file_long_lines",
    "wrap_js_long_lines",
    "wrap_python_long_lines",
]
