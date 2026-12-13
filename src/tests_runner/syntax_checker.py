# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Vérification syntaxique préalable des fichiers Python et Node.js."""

import ast
import os
from pathlib import Path
import subprocess
from typing import List, Optional, Set, Tuple

from tests_runner.suite_helpers import find_node_binary

SKIP_DIRS: Set[str] = {
    "__pycache__", ".venv", "venv", ".git",
    ".watch_clipboard", ".native_host", "node_modules", "build", "dist",
}


def _collect_files_by_ext(root_dirs: List[str], ext: str) -> List[str]:
    """Retourne les chemins absolus triés et dédupliqués pour ext."""
    found: List[str] = []
    seen: Set[str] = set()
    for root_dir in root_dirs:
        if not os.path.isdir(root_dir):
            continue
        for curr_root, dirs, files in os.walk(root_dir):
            kept: List[str] = []
            for d_name in sorted(dirs):
                if d_name not in SKIP_DIRS and not d_name.startswith("."):
                    kept.append(d_name)
            dirs[:] = kept
            for fname in sorted(files):
                if not fname.endswith(ext):
                    continue
                full_p: str = os.path.realpath(os.path.join(curr_root, fname))
                norm_p: str = os.path.normcase(full_p)
                if norm_p not in seen:
                    seen.add(norm_p)
                    found.append(full_p)
    return found


def check_python_syntax(
    scan_dirs: List[str], base_dir: str
) -> Tuple[int, List[str]]:
    """Vérifie la syntaxe Python via ast.parse sans exécuter le code."""
    py_files: List[str] = _collect_files_by_ext(scan_dirs, ".py")
    errors: List[str] = []
    for fpath in py_files:
        rel_p: str = os.path.relpath(fpath, base_dir).replace("\\", "/")
        try:
            src: str = Path(fpath).read_text(encoding="utf-8")
            ast.parse(src, filename=rel_p)
        except (SyntaxError, ValueError) as exc:
            ln: int = getattr(exc, "lineno", None) or 1
            msg: str = getattr(exc, "msg", None) or str(exc)
            errors.append(f"{rel_p} (ligne {ln}): SyntaxError: {msg}")
        except OSError as exc:
            errors.append(f"{rel_p}: lecture impossible ({exc})")
    return len(py_files), errors
def check_node_syntax(
    scan_dirs: List[str],
    base_dir: str,
    node_bin: Optional[str] = None,
) -> Tuple[int, List[str]]:
    """Vérifie la syntaxe JavaScript via `node --check` avec timeout."""
    js_files: List[str] = _collect_files_by_ext(scan_dirs, ".js")
    if not js_files:
        return 0, []
    bin_path: str = node_bin or find_node_binary(Path(base_dir)) or "node"
    errors: List[str] = []
    for fpath in js_files:
        rel_p: str = os.path.relpath(fpath, base_dir).replace("\\", "/")
        try:
            res = subprocess.run(
                [bin_path, "--check", fpath],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15.0,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            errors.append(f"{rel_p}: échec node --check ({exc})")
            continue
        if res.returncode != 0:
            raw_err: str = (res.stderr or res.stdout).strip()
            first_ln: str = next(iter(raw_err.splitlines()), "SyntaxError")
            errors.append(f"{rel_p}: {first_ln}")
    return len(js_files), errors


def has_node_test_files(tests_dir: str) -> bool:
    """Indique si tests_dir contient au moins un fichier *.test.js."""
    if not os.path.isdir(tests_dir):
        return False
    for fname in os.listdir(tests_dir):
        if fname.endswith(".test.js"):
            return True
    return False
