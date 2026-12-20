# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Formatage automatique Python (ruff / black) avant audit qualité."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import List, Optional, Tuple


def find_python_formatter(
    search_root: Optional[Path] = None,
) -> Optional[Tuple[str, str]]:
    """Recherche ruff ou black dans le .venv ou le PATH système."""
    bins_dir: List[Path] = [Path(sys.executable).resolve().parent]
    if search_root is not None:
        for base in (search_root, search_root.parent, search_root.parent.parent):
            for venv_name in (".venv", "venv"):
                sub: str = "Scripts" if os.name == "nt" else "bin"
                bins_dir.append(base / venv_name / sub)
    ext: str = ".exe" if os.name == "nt" else ""
    for tool in ("ruff", "black"):
        for folder in bins_dir:
            cand: Path = folder / f"{tool}{ext}"
            if cand.is_file():
                return tool, str(cand)
        sys_bin: Optional[str] = shutil.which(f"{tool}{ext}") or shutil.which(tool)
        if sys_bin:
            return tool, sys_bin
    return None


def format_python_dirs(
    scan_dirs: List[str],
    project_root: str,
    line_length: int = 88,
) -> Optional[str]:
    """Formate les répertoires cibles via ruff ou black si disponible."""
    existing: List[str] = [d for d in scan_dirs if os.path.exists(d)]
    if not existing:
        return None
    found = find_python_formatter(Path(project_root))
    if found is None:
        return None
    tool_name, bin_path = found
    if tool_name == "ruff":
        cmd: List[str] = [
            bin_path,
            "format",
            "--quiet",
            "--line-length",
            str(line_length),
            *existing,
        ]
    else:
        cmd = [
            bin_path,
            "--quiet",
            "--line-length",
            str(line_length),
            *existing,
        ]
    try:
        subprocess.run(
            cmd,
            cwd=project_root,
            capture_output=True,
            text=True,
            timeout=60.0,
            check=False,
        )
    except Exception:
        return None
    return tool_name
