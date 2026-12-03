# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Découverte de l'environnement (.venv, dossiers sources, suites) et presse-papier."""

import os
import sys
from typing import Any, Dict, List, Optional, Tuple


def resolve_venv_python(project_root: str) -> Optional[str]:
    """Retourne l'exécutable Python du .venv/venv local s'il diffère de l'actif."""
    curr_exe: str = os.path.normcase(os.path.abspath(sys.executable))
    for venv_name in (".venv", "venv"):
        if os.name == "nt":
            cand: str = os.path.join(project_root, venv_name, "Scripts", "python.exe")
        else:
            cand = os.path.join(project_root, venv_name, "bin", "python")
        if os.path.isfile(cand):
            if os.path.normcase(os.path.abspath(cand)) != curr_exe:
                return cand
            return None
    return None


def copy_to_clipboard(text: str) -> None:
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
def resolve_scan_dirs(project_root: str, config: Dict[str, Any]) -> List[str]:
    """Retourne la liste des répertoires sources à auditer et mesurer."""
    configured = config.get("source_dirs")
    if isinstance(configured, list) and configured:
        return [
            os.path.join(project_root, d)
            for d in configured
            if os.path.isdir(os.path.join(project_root, d))
        ]
    src_dir: str = os.path.join(project_root, "src")
    return [src_dir] if os.path.isdir(src_dir) else [project_root]


def discover_project_suites(
    project_root: str, config: Dict[str, Any]
) -> List[Tuple[str, str, str]]:
    """Retourne la liste (label, tests_dir, top_level_dir) à exécuter."""
    src_dir: str = os.path.join(project_root, "src")
    if os.path.isdir(src_dir) and src_dir not in sys.path:
        sys.path.insert(0, src_dir)
    configured = config.get("suites")
    suites: List[Tuple[str, str, str]] = []
    if isinstance(configured, list) and configured:
        for sub in configured:
            tests_dir: str = os.path.join(project_root, sub, "tests")
            if os.path.isdir(tests_dir):
                suites.append((sub, tests_dir, project_root))
        return suites
    root_tests: str = os.path.join(project_root, "tests")
    if os.path.isdir(root_tests):
        return [(os.path.basename(project_root), root_tests, project_root)]
    for entry in sorted(os.listdir(project_root)):
        if entry.startswith(".") or entry in {"venv", "__pycache__", "build", "dist"}:
            continue
        sub_tests: str = os.path.join(project_root, entry, "tests")
        if os.path.isdir(sub_tests):
            suites.append((entry, sub_tests, project_root))
    return suites
