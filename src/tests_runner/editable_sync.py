# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Synchronisation locale des dépôts frères déclarés dans requirements-dev.txt."""

import json
import os
from pathlib import Path
import subprocess
from typing import List, Set
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

_EDITABLE_PROBE: str = (
    "import importlib.metadata as m, json\n"
    "urls = []\n"
    "for d in m.distributions():\n"
    "    raw = d.read_text('direct_url.json')\n"
    "    if not raw:\n"
    "        continue\n"
    "    info = json.loads(raw)\n"
    "    if info.get('dir_info', {}).get('editable'):\n"
    "        urls.append(info.get('url', ''))\n"
    "print(json.dumps(urls))\n"
)


def is_ci_environment() -> bool:
    """Indique si l'exécution tourne dans un pipeline CI distant."""
    for var_name in ("CI", "GITHUB_ACTIONS", "GITLAB_CI", "TF_BUILD"):
        val: str = os.environ.get(var_name, "").strip().lower()
        if val in ("1", "true", "yes"):
            return True
    return False


def parse_editable_dev_paths(req_dev_path: str) -> List[str]:
    """Extrait les chemins locaux existants déclarés en -e dans requirements-dev.txt."""
    if not req_dev_path or not os.path.isfile(req_dev_path):
        return []
    base_dir: str = os.path.dirname(os.path.realpath(req_dev_path))
    found: List[str] = []
    seen: Set[str] = set()
    try:
        raw_lines: List[str] = (
            Path(req_dev_path).read_text(encoding="utf-8").splitlines()
        )
    except OSError:
        return []
    for raw_ln in raw_lines:
        clean: str = raw_ln.split("#", 1)[0].strip()
        if not clean:
            continue
        rel_target: str = ""
        if clean.startswith("-e "):
            rel_target = clean[3:].strip()
        elif clean.startswith("--editable "):
            rel_target = clean[11:].strip()
        elif clean.startswith("--editable="):
            rel_target = clean[11:].strip()
        if not rel_target:
            continue
        cand_abs: str = os.path.realpath(os.path.join(base_dir, rel_target))
        norm_key: str = os.path.normcase(cand_abs)
        if norm_key in seen or not os.path.isdir(cand_abs):
            continue
        has_manifest: bool = os.path.isfile(
            os.path.join(cand_abs, "pyproject.toml")
        ) or os.path.isfile(os.path.join(cand_abs, "setup.py"))
        if has_manifest:
            seen.add(norm_key)
            found.append(cand_abs)
    return found


def _file_url_to_real_path(file_url: str) -> str:
    """Convertit une URL file:// issue de direct_url.json en chemin réel."""
    parsed = urlparse(file_url)
    if parsed.scheme.lower() != "file":
        return ""
    local_p: str = url2pathname(unquote(parsed.path))
    return os.path.normcase(os.path.realpath(local_p))


def get_installed_editable_paths(venv_py: str) -> Set[str]:
    """Retourne les chemins réels normalisés des paquets liés en -e dans venv_py."""
    try:
        proc = subprocess.run(
            [venv_py, "-c", _EDITABLE_PROBE],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15.0,
            check=False,
        )
    except Exception:
        return set()
    if proc.returncode != 0:
        return set()
    try:
        raw_urls = json.loads(proc.stdout.strip() or "[]")
    except json.JSONDecodeError:
        return set()
    if not isinstance(raw_urls, list):
        return set()
    paths_out: Set[str] = set()
    for url_item in raw_urls:
        real_p: str = _file_url_to_real_path(str(url_item))
        if real_p:
            paths_out.add(real_p)
    return paths_out


def sync_editable_dev_deps(venv_py: str, project_root: str) -> List[str]:
    """Lie en -e les dépôts locaux de requirements-dev.txt non encore éditables."""
    if is_ci_environment():
        return []
    req_dev: str = os.path.join(os.path.realpath(project_root), "requirements-dev.txt")
    targets: List[str] = parse_editable_dev_paths(req_dev)
    if not targets:
        return []
    installed_editables: Set[str] = get_installed_editable_paths(venv_py)
    missing: List[str] = [
        t for t in targets if os.path.normcase(t) not in installed_editables
    ]
    if not missing:
        return []
    linked: List[str] = []
    for target_dir in missing:
        name: str = os.path.basename(target_dir)
        print(f"[VENV] Liaison locale editable (-e) : {name}...", flush=True)
        res = subprocess.run(
            [venv_py, "-m", "pip", "install", "--no-deps", "-e", target_dir],
            check=False,
        )
        if res.returncode == 0:
            linked.append(target_dir)
    return linked
