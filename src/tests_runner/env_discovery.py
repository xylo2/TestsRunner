# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Découverte/création du .venv, dossiers sources, suites et presse-papier."""

import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple

from tests_runner.config_loader import load_project_config, read_full_toml
from tests_runner.editable_sync import sync_editable_dev_deps
from tests_runner.url_fixer import repair_project_urls


def _find_existing_venv_python(project_root: str) -> Optional[str]:
    """Retourne le chemin vers l'exécutable Python d'un .venv/venv existant."""
    parent_root: str = os.path.dirname(os.path.abspath(project_root))
    for base in (project_root, parent_root):
        for venv_name in (".venv", "venv"):
            if os.name == "nt":
                cand: str = os.path.join(base, venv_name, "Scripts", "python.exe")
            else:
                cand = os.path.join(base, venv_name, "bin", "python")
            if os.path.isfile(cand):
                return cand
    return None


def _pyproject_package_info(pyproject: str) -> Tuple[bool, bool]:
    """Indique si pyproject.toml définit un paquet installable et un extra dev."""
    data: Dict[str, Any] = read_full_toml(pyproject)
    if data:
        is_pkg: bool = "project" in data or "build-system" in data
        proj = data.get("project")
        opt_deps = proj.get("optional-dependencies") if isinstance(proj, dict) else {}
        has_dev: bool = isinstance(opt_deps, dict) and "dev" in opt_deps
        return is_pkg, has_dev
    if not os.path.isfile(pyproject):
        return False, False
    try:
        raw_txt: str = Path(pyproject).read_text(encoding="utf-8")
    except OSError:
        return False, False
    return "[project]" in raw_txt or "[build-system]" in raw_txt, False


def _ensure_coverage_installed(venv_py: str) -> None:
    """Installe coverage dans le .venv s'il n'est pas encore présent."""
    check_res = subprocess.run(
        [venv_py, "-c", "import coverage"], capture_output=True, check=False
    )
    if check_res.returncode != 0:
        subprocess.run([venv_py, "-m", "pip", "install", "coverage>=7.0"], check=True)


def _install_venv_deps(
    venv_py: str, project_root: str, pyproject: str, req_txt: str
) -> None:
    """Installe les dépendances (y compris [dev]), coverage et tests_runner."""
    venv_root: str = os.path.dirname(os.path.dirname(venv_py))
    marker: str = os.path.join(venv_root, ".deps_installed")
    if os.path.isfile(marker):
        _ensure_coverage_installed(venv_py)
        return
    cfg: Dict[str, Any] = load_project_config(project_root)
    repair_project_urls(
        Path(project_root),
        extra_excluded_dirs=cfg.get("extra_excluded_dirs", []),
        extra_artifacts=cfg.get("temp_artifacts", []),
        extra_domains=cfg.get("canonical_domains", {}),
        url_replacements=cfg.get("url_replacements", {}),
        repo_name=str(cfg.get("repo_name", "")),
    )
    print("[VENV] Installation des dépendances du projet...", flush=True)
    subprocess.run([venv_py, "-m", "pip", "install", "--upgrade", "pip"], check=True)
    is_pkg, has_dev = _pyproject_package_info(pyproject)
    if is_pkg:
        subprocess.run(
            [venv_py, "-m", "pip", "install", "-e", project_root], check=True
        )
        if has_dev:
            subprocess.run(
                [venv_py, "-m", "pip", "install", "-e", f"{project_root}[dev]"],
                check=False,
            )
    if os.path.isfile(req_txt):
        subprocess.run([venv_py, "-m", "pip", "install", "-r", req_txt], check=True)
    runner_root: str = os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    )
    if os.path.isfile(os.path.join(runner_root, "pyproject.toml")):
        subprocess.run([venv_py, "-m", "pip", "install", "-e", runner_root], check=True)
    _ensure_coverage_installed(venv_py)
    with open(marker, "w", encoding="utf-8") as f_m:
        f_m.write("ok\n")


def resolve_venv_python(project_root: str) -> Optional[str]:
    """Crée le .venv si absent, synchronise les -e locaux et retourne son Python."""
    curr_exe: str = os.path.normcase(os.path.abspath(sys.executable))
    pyproject: str = os.path.join(project_root, "pyproject.toml")
    req_txt: str = os.path.join(project_root, "requirements.txt")
    existing: Optional[str] = _find_existing_venv_python(project_root)
    if existing is None:
        if not os.path.isfile(pyproject) and not os.path.isfile(req_txt):
            return None
        venv_dir: str = os.path.join(project_root, ".venv")
        print(f"[VENV] Création de l'environnement virtuel {venv_dir}...", flush=True)
        subprocess.run([sys.executable, "-m", "venv", venv_dir], check=True)
        existing = _find_existing_venv_python(project_root)
    if existing is None:
        return None
    if os.path.isfile(pyproject) or os.path.isfile(req_txt):
        _install_venv_deps(existing, project_root, pyproject, req_txt)
    sync_editable_dev_deps(existing, project_root)
    if os.path.normcase(os.path.abspath(existing)) != curr_exe:
        return existing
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
        dirs_out: List[str] = []
        for rel_dir in configured:
            cand: str = os.path.join(project_root, rel_dir)
            if os.path.isdir(cand):
                dirs_out.append(cand)
        return dirs_out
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
            nested_tests: str = os.path.join(project_root, sub, "tests")
            direct_dir: str = os.path.join(project_root, sub)
            if os.path.isdir(nested_tests):
                suites.append((sub, nested_tests, project_root))
            elif os.path.isdir(direct_dir):
                lbl: str = os.path.basename(project_root) if sub == "tests" else sub
                suites.append((lbl, direct_dir, project_root))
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
