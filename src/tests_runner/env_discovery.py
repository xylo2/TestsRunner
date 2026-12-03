# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Découverte/création du .venv, dossiers sources, suites et presse-papier."""

import os
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple


def _find_existing_venv_python(project_root: str) -> Optional[str]:
    """Retourne le chemin vers l'exécutable Python d'un .venv/venv existant."""
    for venv_name in (".venv", "venv"):
        if os.name == "nt":
            cand: str = os.path.join(project_root, venv_name, "Scripts", "python.exe")
        else:
            cand = os.path.join(project_root, venv_name, "bin", "python")
        if os.path.isfile(cand):
            return cand
    return None


def _bootstrap_venv(project_root: str, pyproject: str, req_txt: str) -> Optional[str]:
    """Crée .venv et installe les dépendances du projet et tests_runner."""
    venv_dir: str = os.path.join(project_root, ".venv")
    print(f"[VENV] Création de l'environnement virtuel {venv_dir}...", flush=True)
    subprocess.run([sys.executable, "-m", "venv", venv_dir], check=True)
    venv_py: Optional[str] = _find_existing_venv_python(project_root)
    if venv_py is None:
        return None
    print("[VENV] Installation des dépendances du projet...", flush=True)
    subprocess.run([venv_py, "-m", "pip", "install", "--upgrade", "pip"], check=True)
    if os.path.isfile(pyproject):
        subprocess.run([venv_py, "-m", "pip", "install", "-e", project_root], check=True)
    elif os.path.isfile(req_txt):
        subprocess.run([venv_py, "-m", "pip", "install", "-r", req_txt], check=True)
    runner_root: str = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if os.path.isfile(os.path.join(runner_root, "pyproject.toml")):
        subprocess.run([venv_py, "-m", "pip", "install", "--no-deps", "-e", runner_root], check=True)
    return venv_py


def resolve_venv_python(project_root: str) -> Optional[str]:
    """Crée le .venv si absent et retourne son exécutable Python."""
    curr_exe: str = os.path.normcase(os.path.abspath(sys.executable))
    existing: Optional[str] = _find_existing_venv_python(project_root)
    if existing is not None:
        return existing if os.path.normcase(os.path.abspath(existing)) != curr_exe else None
    pyproject: str = os.path.join(project_root, "pyproject.toml")
    req_txt: str = os.path.join(project_root, "requirements.txt")
    if not os.path.isfile(pyproject) and not os.path.isfile(req_txt):
        return None
    return _bootstrap_venv(project_root, pyproject, req_txt)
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
