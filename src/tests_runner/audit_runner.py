# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Exécution coordonnée des audits qualité du code et des tests."""

from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

from tests_runner.code_formatter import format_python_dirs
from tests_runner.code_rules import check_directory_rules
from tests_runner.code_size_checker import check_directory_sizes
from tests_runner.e2e_runner import find_e2e_script
from tests_runner.env_discovery import discover_project_suites, resolve_scan_dirs
from tests_runner.suite_size_checker import check_e2e_sizes, check_test_suite_sizes
from tests_runner.test_quality_checker import check_test_quality
from tests_runner.url_fixer import repair_project_urls


def _audit_suites_quality(
    project_root: str,
    config: Dict[str, Any],
    all_errors: List[str],
    all_warnings: List[str],
) -> None:
    """Audite la qualité et la taille des fichiers de tests (assertions, mocks)."""
    suites = discover_project_suites(project_root, config)
    test_dirs: List[str] = [t_dir for _, t_dir, _ in suites]
    t_f_errs, t_warns, t_fn_errs = check_test_suite_sizes(
        test_dirs,
        project_root,
        warn_test_file_lines=int(config.get("warn_test_file_lines", 350)),
        max_test_file_lines=int(config.get("max_test_file_lines", 450)),
        warn_test_func_lines=int(config.get("warn_test_function_lines", 60)),
        max_test_func_lines=int(config.get("max_test_function_lines", 90)),
    )
    all_errors.extend(t_f_errs + t_fn_errs)
    all_warnings.extend(t_warns)
    if not bool(config.get("audit_test_quality", True)):
        return
    weak_issues: List[str] = check_test_quality(test_dirs, project_root)
    if not weak_issues:
        return
    if bool(config.get("fail_on_weak_tests", True)):
        all_errors.extend(weak_issues)
    else:
        all_warnings.extend(weak_issues)


def _audit_source_dirs(
    project_root: str,
    config: Dict[str, Any],
    auto_fix: bool,
    all_errors: List[str],
    all_warnings: List[str],
) -> None:
    """Contrôle SPDX, docstrings et tailles des fichiers et fonctions."""
    require_spdx: bool = bool(config.get("require_spdx", True))
    extra_excl: Iterable[str] = config.get("extra_excluded_dirs", ())
    warn_file: int = int(config.get("warn_file_lines", 210))
    max_file: int = int(config.get("max_file_lines", 250))
    warn_func: int = int(config.get("warn_function_lines", 35))
    max_func: int = int(config.get("max_function_lines", 50))
    for scan_root in resolve_scan_dirs(project_root, config):
        all_errors.extend(
            check_directory_rules(
                scan_root,
                require_spdx=require_spdx,
                auto_fix=auto_fix,
                extra_excluded=extra_excl,
            )
        )
        f_errs, f_warns, fn_errs = check_directory_sizes(
            scan_root,
            max_file_lines=max_file,
            warn_func_lines=warn_func,
            max_func_lines=max_func,
            warn_file_lines=warn_file,
            extra_excluded=extra_excl,
        )
        all_errors.extend(f_errs + fn_errs)
        all_warnings.extend(f_warns)
    e2e_f_errs, e2e_warns, e2e_fn_errs = check_e2e_sizes(
        project_root,
        e2e_script=find_e2e_script(project_root),
        warn_e2e_lines=int(config.get("warn_e2e_file_lines", 300)),
        max_e2e_lines=int(config.get("max_e2e_file_lines", 400)),
        warn_func_lines=warn_func,
        max_func_lines=max_func,
        extra_excluded=extra_excl,
    )
    all_errors.extend(e2e_f_errs + e2e_fn_errs)
    all_warnings.extend(e2e_warns)


def run_project_audits(
    project_root: str,
    config: Dict[str, Any],
    auto_fix: bool,
    check_only: bool = False,
    allow_format: bool = True,
) -> Tuple[List[str], List[str], List[str]]:
    """Exécute le formatage, la réparation d'URLs, SPDX, tailles et qualité."""
    extra_excl: Iterable[str] = config.get("extra_excluded_dirs", ())
    should_format: bool = (
        not check_only and allow_format and bool(config.get("auto_format", True))
    )
    if should_format:
        format_python_dirs(
            resolve_scan_dirs(project_root, config),
            project_root,
            extra_excluded=extra_excl,
        )
    found_artifacts: List[str] = list()
    url_results: Dict[str, int] = repair_project_urls(
        Path(project_root),
        extra_excluded_dirs=extra_excl,
        extra_artifacts=config.get("temp_artifacts", ()),
        extra_domains=config.get("canonical_domains", {}),
        url_replacements=config.get("url_replacements", {}),
        repo_name=str(config.get("repo_name", "")),
        check_only=check_only,
        found_artifacts=found_artifacts,
    )
    repaired_files: List[str] = sorted(k for k, v in url_results.items() if v)
    all_errors: List[str] = list()
    all_warnings: List[str] = list()
    if check_only:
        for artifact in found_artifacts:
            all_errors.append(f"Artefact temporaire interdit : {artifact}")
        for f_path in repaired_files:
            all_errors.append(f"URL/SVG non normalisé : {f_path}")
        repaired_files = list()
    _audit_source_dirs(project_root, config, auto_fix, all_errors, all_warnings)
    _audit_suites_quality(project_root, config, all_errors, all_warnings)
    return all_errors, all_warnings, repaired_files
