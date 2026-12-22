# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Exploration unifiée des fichiers et recherche des outils de l'environnement."""

import os
from pathlib import Path
import shutil
import sys
from typing import Callable, Iterable, Iterator, List, Optional, Set, Tuple

DEFAULT_EXCLUDED_DIRS: Set[str] = {
    "__pycache__",
    ".venv",
    "venv",
    "env",
    ".git",
    ".idea",
    ".vscode",
    ".watch_clipboard",
    ".native_host",
    "node_modules",
    "build",
    "dist",
}


def build_excluded_dirs(
    extra_excluded: Iterable[str] = (),
    include_tests: bool = False,
) -> Set[str]:
    """Construit l'ensemble des répertoires à ignorer lors des parcours."""
    excluded: Set[str] = set(DEFAULT_EXCLUDED_DIRS) | set(extra_excluded)
    if not include_tests:
        excluded.add("tests")
    return excluded


def iter_project_files(
    root_dir: str,
    extensions: Set[str],
    extra_excluded: Iterable[str] = (),
    include_tests: bool = False,
) -> Iterator[Tuple[str, str]]:
    """Parcourt root_dir et produit (chemin_absolu, chemin_relatif_posix)."""
    if not os.path.isdir(root_dir):
        return
    excluded: Set[str] = build_excluded_dirs(extra_excluded, include_tests)
    for curr_root, dirs, files in os.walk(root_dir):
        dirs[:] = sorted(d for d in dirs if d not in excluded and not d.startswith("."))
        for fname in sorted(files):
            ext: str = os.path.splitext(fname)[1].lower()
            if ext not in extensions:
                continue
            full_path: str = os.path.join(curr_root, fname)
            rel_path: str = os.path.relpath(full_path, root_dir).replace("\\", "/")
            yield full_path, rel_path


def find_venv_binary(
    tool_names: Iterable[str],
    search_root: Optional[Path] = None,
    extra_dirs: Iterable[Path] = (),
    which_fn: Optional[Callable[[str], Optional[str]]] = None,
) -> Optional[Tuple[str, str]]:
    """Recherche le premier outil disponible dans extra_dirs, venv ou PATH."""
    bins_dir: List[Path] = list(extra_dirs)
    bins_dir.append(Path(sys.executable).resolve().parent)
    if search_root is not None:
        sub: str = "Scripts" if os.name == "nt" else "bin"
        for base in (search_root, search_root.parent, search_root.parent.parent):
            for venv_name in (".venv", "venv"):
                bins_dir.append(base / venv_name / sub)
    win_exts: Tuple[str, ...] = (".exe", ".cmd", "") if os.name == "nt" else ("",)
    lookup = which_fn or shutil.which
    for tool in tool_names:
        for folder in bins_dir:
            for ext in win_exts:
                cand: Path = folder / f"{tool}{ext}"
                if cand.is_file():
                    return tool, str(cand)
        sys_bin: Optional[str] = lookup(tool)
        if sys_bin:
            return tool, sys_bin
    return None
