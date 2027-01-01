# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Contrôle de taille effective des fichiers et fonctions E2E et de tests."""

import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from tests_runner.code_size_checker import (
    E2E_EXTENSIONS,
    MAX_CSS_LINES,
    MAX_E2E_FILE_LINES,
    MAX_FILE_LINES,
    MAX_FUNCTION_LINES,
    MAX_TEST_FILE_LINES,
    MAX_TEST_FUNC_LINES,
    SKIP_DIRS,
    WARN_CSS_LINES,
    WARN_E2E_FILE_LINES,
    WARN_FILE_LINES,
    WARN_FUNCTION_LINES,
    WARN_TEST_FILE_LINES,
    WARN_TEST_FUNC_LINES,
    _audit_single_file_sizes,
)
from tests_runner.effective_lines import get_effective_line_set


def measure_file_effective_lines(
    rel_path: str,
    source: str,
    config: Optional[Dict[str, Any]] = None,
) -> Optional[Tuple[int, int, int]]:
    """Retourne (lignes_effectives, warn, max) selon la catégorie du fichier."""
    cfg: Dict[str, Any] = config or {}
    norm: str = rel_path.replace("\\", "/")
    parts: List[str] = [seg.lower() for seg in norm.split("/") if seg]
    fname: str = parts[-1] if parts else ""
    ext: str = os.path.splitext(fname)[1].lower()
    if ext not in {".py", ".js", ".css"}:
        return None
    eff_count: int = len(get_effective_line_set(source, ext))
    if fname == "run_e2e_chromium.py" or "e2e" in parts[:-1]:
        w_lim = int(cfg.get("warn_e2e_file_lines", WARN_E2E_FILE_LINES))
        m_lim = int(cfg.get("max_e2e_file_lines", MAX_E2E_FILE_LINES))
        return eff_count, w_lim, m_lim
    if (ext == ".py" and fname.startswith("test_")) or fname.endswith(".test.js"):
        w_lim = int(cfg.get("warn_test_file_lines", WARN_TEST_FILE_LINES))
        m_lim = int(cfg.get("max_test_file_lines", MAX_TEST_FILE_LINES))
        return eff_count, w_lim, m_lim
    if ext == ".css":
        return eff_count, WARN_CSS_LINES, MAX_CSS_LINES
    w_lim = int(cfg.get("warn_file_lines", WARN_FILE_LINES))
    m_lim = int(cfg.get("max_file_lines", MAX_FILE_LINES))
    return eff_count, w_lim, m_lim


def check_e2e_sizes(
    project_root: str,
    e2e_script: Optional[Path] = None,
    warn_e2e_lines: int = WARN_E2E_FILE_LINES,
    max_e2e_lines: int = MAX_E2E_FILE_LINES,
    warn_func_lines: int = WARN_FUNCTION_LINES,
    max_func_lines: int = MAX_FUNCTION_LINES,
    extra_excluded: Iterable[str] = (),
) -> Tuple[List[str], List[str], List[str]]:
    """Contrôle la taille effective du lanceur E2E et des dossiers e2e/."""
    out_lists: Tuple[List[str], List[str], List[str]] = (list(), list(), list())
    bounds: Tuple[int, int, int, int] = (
        warn_e2e_lines,
        max_e2e_lines,
        warn_func_lines,
        max_func_lines,
    )
    seen: Set[str] = set()
    excluded: Set[str] = (SKIP_DIRS - {"tests"}) | set(extra_excluded)
    if e2e_script is not None and e2e_script.is_file():
        real_s: str = os.path.realpath(str(e2e_script))
        seen.add(os.path.normcase(real_s))
        rel_s: str = os.path.relpath(real_s, project_root).replace("\\", "/")
        _audit_single_file_sizes(real_s, rel_s, ".py", bounds, out_lists)
    for curr_root, dirs, files in os.walk(project_root):
        dirs[:] = sorted(d for d in dirs if d not in excluded and not d.startswith("."))
        if os.path.basename(curr_root).lower() != "e2e":
            continue
        for fname in sorted(files):
            ext: str = os.path.splitext(fname)[1].lower()
            if ext not in E2E_EXTENSIONS:
                continue
            full_path: str = os.path.realpath(os.path.join(curr_root, fname))
            norm_k: str = os.path.normcase(full_path)
            if norm_k in seen:
                continue
            seen.add(norm_k)
            rel_p: str = os.path.relpath(full_path, project_root).replace("\\", "/")
            _audit_single_file_sizes(full_path, rel_p, ext, bounds, out_lists)
    return out_lists


def check_test_suite_sizes(
    test_dirs: List[str],
    base_dir: str,
    warn_test_file_lines: int = WARN_TEST_FILE_LINES,
    max_test_file_lines: int = MAX_TEST_FILE_LINES,
    warn_test_func_lines: int = WARN_TEST_FUNC_LINES,
    max_test_func_lines: int = MAX_TEST_FUNC_LINES,
) -> Tuple[List[str], List[str], List[str]]:
    """Contrôle la taille effective des fichiers et fonctions de tests unitaires."""
    out_lists: Tuple[List[str], List[str], List[str]] = (list(), list(), list())
    bounds: Tuple[int, int, int, int] = (
        warn_test_file_lines,
        max_test_file_lines,
        warn_test_func_lines,
        max_test_func_lines,
    )
    excluded: Set[str] = (SKIP_DIRS - {"tests"}) | {"e2e"}
    seen: Set[str] = set()
    for t_dir in test_dirs:
        if not os.path.isdir(t_dir):
            continue
        for curr_root, dirs, files in os.walk(t_dir):
            dirs[:] = sorted(
                d for d in dirs if d not in excluded and not d.startswith(".")
            )
            for fname in sorted(files):
                ext: str = os.path.splitext(fname)[1].lower()
                is_unit: bool = (
                    ext == ".py" and fname.startswith("test_")
                ) or fname.endswith(".test.js")
                if not is_unit:
                    continue
                full_p: str = os.path.realpath(os.path.join(curr_root, fname))
                norm_k: str = os.path.normcase(full_p)
                if norm_k in seen:
                    continue
                seen.add(norm_k)
                rel_p: str = os.path.relpath(full_p, base_dir).replace("\\", "/")
                _audit_single_file_sizes(
                    full_p,
                    rel_p,
                    ext,
                    bounds,
                    out_lists,
                    include_js_test_cases=True,
                )
    return out_lists
