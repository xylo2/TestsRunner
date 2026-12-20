# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Détection et exécution automatique des vérifications et builds TypeScript."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Dict, List, Optional, Protocol, Tuple

from tests_runner.suite_helpers import find_node_binary


class TsStageSink(Protocol):
    """Contrat minimal attendu pour journaliser les étapes TypeScript."""

    def add(self, label: str, status: str, detail: str = "") -> None:
        """Enregistre le statut d'une étape."""


class TsExecutionTarget(Protocol):
    """Contrat typé transmis par l'orchestrateur au constructeur TS."""

    project_root: str
    stages: TsStageSink
    failed_names: List[str]


def find_npm_binary(search_root: Optional[Path] = None) -> Optional[str]:
    """Recherche l'exécutable npm à côté de node, dans venv ou PATH."""
    candidates: List[Path] = []
    node_bin: Optional[str] = find_node_binary(search_root)
    if node_bin:
        node_dir: Path = Path(node_bin).resolve().parent
        candidates.extend([node_dir / "npm.cmd", node_dir / "npm"])
    py_dir: Path = Path(sys.executable).resolve().parent
    candidates.extend([py_dir / "npm.cmd", py_dir / "npm"])
    if search_root is not None:
        for base in (search_root, search_root.parent, search_root.parent.parent):
            for venv_name in (".venv", "venv"):
                candidates.extend([
                    base / venv_name / "Scripts" / "npm.cmd",
                    base / venv_name / "bin" / "npm",
                ])
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    return shutil.which("npm.cmd") or shutil.which("npm")


def get_package_scripts(suite_root: Path) -> Dict[str, str]:
    """Lit les scripts déclarés dans package.json s'il existe."""
    pkg_file: Path = suite_root / "package.json"
    if not pkg_file.is_file():
        return {}
    try:
        raw: str = pkg_file.read_text(encoding="utf-8-sig")
        data = json.loads(raw)
        scripts = data.get("scripts")
        if isinstance(scripts, dict):
            return {str(k): str(v) for k, v in scripts.items()}
    except Exception:
        return {}
    return {}


def _run_npm_script(
    npm_bin: str,
    suite_root: Path,
    script_name: str,
    label: str,
    stage_title: str,
) -> Tuple[bool, str]:
    """Exécute un script npm (typecheck ou build) et formate son diagnostic."""
    env: Dict[str, str] = os.environ.copy()
    npm_dir: str = str(Path(npm_bin).resolve().parent)
    cur_path: str = env.get("PATH", "")
    if npm_dir not in cur_path:
        env["PATH"] = f"{npm_dir}{os.pathsep}{cur_path}" if cur_path else npm_dir
    try:
        proc = subprocess.run(
            [npm_bin, "run", script_name],
            cwd=str(suite_root),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120.0,
            check=False,
        )
    except Exception as exc:
        hdr = f"=== {stage_title} KO {label} ==="
        return False, f"{hdr}\nErreur exécution npm run {script_name} : {exc}"
    if proc.returncode == 0:
        return True, ""
    merged: str = "\n".join(
        part.strip() for part in (proc.stdout, proc.stderr) if part and part.strip()
    )
    detail: str = merged or f"Code retour {proc.returncode}"
    hdr = f"=== {stage_title} KO {label} ==="
    return False, f"{hdr}\n{detail}"


def _execute_single_ts_step(
    target: TsExecutionTarget,
    npm_bin: str,
    suite_root: Path,
    script_name: str,
    label: str,
    stage_lbl: str,
    stage_title: str,
    fail_tag: str,
) -> Tuple[bool, str]:
    """Exécute une étape npm (typecheck ou build) et met à jour StageTracker."""
    ok_step, diag_step = _run_npm_script(
        npm_bin, suite_root, script_name, label, stage_title
    )
    if not ok_step:
        target.failed_names.append(f"[{label}] {fail_tag}")
        target.stages.add(stage_lbl, "ko", diag_step)
        return False, diag_step
    target.stages.add(stage_lbl, "ok")
    return True, ""


def run_ts_checks_and_build(
    target: TsExecutionTarget,
    label: str,
    tests_dir: str,
) -> Tuple[bool, str]:
    """Exécute typecheck puis build npm si déclarés, avec arrêt en cascade."""
    suite_root: Path = Path(tests_dir).resolve().parent
    scripts: Dict[str, str] = get_package_scripts(suite_root)
    has_tc: bool = "typecheck" in scripts
    has_build: bool = "build" in scripts
    tc_lbl: str = f"vérification TypeScript ({label})"
    bld_lbl: str = f"build TypeScript ({label})"
    if not has_tc and not has_build:
        target.stages.add(tc_lbl, "non exécutés")
        target.stages.add(bld_lbl, "non exécutés")
        return True, ""
    npm_bin: Optional[str] = find_npm_binary(Path(target.project_root))
    if not npm_bin:
        err_msg: str = "Exécutable npm introuvable pour le build TypeScript."
        target.failed_names.append(f"[{label}] environnement npm")
        target.stages.add(tc_lbl if has_tc else bld_lbl, "ko", err_msg)
        return False, f"=== TYPESCRIPT KO {label} ===\n{err_msg}"
    if has_tc:
        ok_tc, diag_tc = _execute_single_ts_step(
            target, npm_bin, suite_root, "typecheck",
            label, tc_lbl, "TYPECHECK TS", "typecheck TypeScript",
        )
        if not ok_tc:
            target.stages.add(bld_lbl, "non exécutés")
            return False, diag_tc
    else:
        target.stages.add(tc_lbl, "non exécutés")
    if has_build:
        return _execute_single_ts_step(
            target, npm_bin, suite_root, "build",
            label, bld_lbl, "BUILD TS", "build TypeScript",
        )
    target.stages.add(bld_lbl, "non exécutés")
    return True, ""
