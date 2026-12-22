# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Fonctions d'exécution déléguées pour les suites Python et Node.js."""

import os
import re
import subprocess
from typing import Any, Callable, Dict, List, Optional, Tuple

from tests_runner.suite_helpers import (
    build_node_filter_pattern,
    run_node_tests_with_runner,
)


def parse_node_spec_output(output: str) -> Tuple[int, int]:
    """Extrait le nombre total et le nombre d'échecs depuis Node."""
    total, failed = 0, 0
    for line in output.splitlines():
        clean: str = line.strip()
        m_tests = re.match(r"^(?:ℹ\s+)?tests\s+(\d+)$", clean)
        if m_tests:
            total = int(m_tests.group(1))
        m_fail = re.match(r"^(?:ℹ\s+)?fail\s+(\d+)$", clean)
        if m_fail:
            failed = int(m_fail.group(1))
    return total, failed


def run_node_cmd(
    executor: Any,
    cmd: List[str],
    env: Dict[str, str],
    label: str,
    progress_cb: Optional[Callable[[str], None]],
) -> Tuple[int, int, str]:
    """Lance le sous-processus Node.js et analyse sa sortie."""
    proc: Optional[subprocess.Popen[str]] = None
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=executor.project_root,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            **executor._isolated_popen_kwargs(),
        )
        combined: str = executor._stream_node_process(proc, progress_cb, label)
    except Exception as exc:
        if proc is not None:
            executor._kill_process_tree(proc)
        return 1, 1, f"ÉCHECS {label} (1/1)\nErreur exécution Node.js : {exc}"
    total, failed = parse_node_spec_output(combined)
    if failed == 0 and proc.returncode != 0:
        failed, total = 1, max(total, 1)
    if failed == 0:
        return total, 0, ""
    return total, failed, f"ÉCHECS {label} ({failed}/{total})\n{combined.strip()}"


def run_unittest_suite(
    tests_dir: str,
    top_level_dir: Optional[str] = None,
    label: str = "python",
    test_filter: Optional[List[str]] = None,
    cov_data_file: Optional[str] = "",
    cov_sources: Optional[List[str]] = None,
    failed_collector: Optional[List[str]] = None,
) -> Tuple[int, int, str]:
    """Exécute la suite unittest dans un worker isolé."""
    from tests_runner.suite_executor import SuiteExecutor

    proj_root: str = os.path.abspath(
        top_level_dir or os.path.dirname(os.path.abspath(tests_dir))
    )
    executor = SuiteExecutor(proj_root)
    res = executor.run_unittest_suite(
        tests_dir,
        top_level_dir=top_level_dir,
        label=label,
        test_ids=test_filter,
        cov_data_file=cov_data_file,
        cov_sources=cov_sources,
    )
    if failed_collector is not None:
        failed_collector.extend(executor.failed_names)
    return res


def run_python_suite(
    tests_dir: str, top_level_dir: Optional[str] = None, label: str = "python"
) -> Tuple[int, int, str]:
    """Compatibilité ascendante : exécute une suite unittest."""
    return run_unittest_suite(tests_dir, top_level_dir=top_level_dir, label=label)


def run_node_tests(
    tests_dir: str,
    label: str = "node",
    test_filter: Optional[List[str]] = None,
    v8_cov_dir: Optional[str] = "",
    runner_fn: Optional[Callable[..., Any]] = None,
    failed_collector: Optional[List[str]] = None,
) -> Tuple[int, int, str]:
    """Exécute une suite Node.js via SuiteExecutor."""
    from tests_runner.suite_executor import SuiteExecutor

    pattern: Optional[str] = build_node_filter_pattern(test_filter)
    if runner_fn is not None:
        return run_node_tests_with_runner(
            tests_dir, label, test_filter, pattern, runner_fn
        )
    proj_root: str = os.path.dirname(os.path.abspath(tests_dir))
    executor = SuiteExecutor(proj_root)
    res = executor.run_node_suite(
        tests_dir,
        label=label,
        test_name_pattern=pattern,
        node_v8_cov_dir=v8_cov_dir,
    )
    if failed_collector is not None:
        failed_collector.extend(executor.failed_names)
    return res
