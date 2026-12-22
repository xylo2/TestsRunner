# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Formatage automatique Python (ruff / black) et découpage > 88 colonnes."""

import os
from pathlib import Path
import shutil
import subprocess
from typing import Iterable, List, Optional, Tuple

from tests_runner.line_wrapper import wrap_directory_long_lines
from tests_runner.project_files import find_venv_binary


def find_python_formatter(
    search_root: Optional[Path] = None,
) -> Optional[Tuple[str, str]]:
    """Recherche ruff ou black dans le .venv puis le PATH système."""
    if search_root is not None:
        in_venv = find_venv_binary(
            ("ruff", "black"), search_root=search_root, which_fn=lambda _: None
        )
        if in_venv is not None:
            return in_venv
    return find_venv_binary(("ruff", "black"), search_root=None, which_fn=shutil.which)


def _run_external_formatter(
    tool_name: str, bin_path: str, existing: List[str], root: str, line_len: int
) -> bool:
    """Exécute ruff format ou black sur les répertoires donnés."""
    sub_args: List[str] = ["format"] if tool_name == "ruff" else []
    cmd: List[str] = [
        bin_path,
        *sub_args,
        "--quiet",
        "--line-length",
        str(line_len),
        *existing,
    ]
    try:
        subprocess.run(
            cmd,
            cwd=root,
            capture_output=True,
            text=True,
            timeout=60.0,
            check=False,
        )
        return True
    except Exception:
        return False


def format_python_dirs(
    scan_dirs: List[str],
    project_root: str,
    line_length: int = 88,
    extra_excluded: Iterable[str] = (),
) -> Optional[str]:
    """Formate les sources via ruff/black puis découpe les lignes > 88 col."""
    existing: List[str] = [d for d in scan_dirs if os.path.exists(d)]
    if not existing:
        return None
    found = find_python_formatter(Path(project_root))
    tool_name: Optional[str] = None
    if found is not None:
        tool_name, bin_path = found
        if not _run_external_formatter(
            tool_name, bin_path, existing, project_root, line_length
        ):
            tool_name = None
    wrapped_cnt: int = wrap_directory_long_lines(
        existing, project_root, limit=line_length, extra_excluded=extra_excluded
    )
    if wrapped_cnt > 0 and found is not None and tool_name is not None:
        _run_external_formatter(
            tool_name, bin_path, existing, project_root, line_length
        )
    if tool_name is not None:
        return tool_name
    return "line_wrapper" if wrapped_cnt > 0 else None
