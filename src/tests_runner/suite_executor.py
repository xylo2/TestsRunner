# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Exécution hybride rapide (in-process) et isolée (GUI) des suites de tests."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Callable, List, Optional, Tuple
import unittest
import warnings

from tests_runner.worker_script import WORKER_SCRIPT

MAX_DIAG_CHARS: int = 12000


def find_node_binary(search_root: Optional[Path] = None) -> Optional[str]:
    """Recherche l'exécutable Node.js dans l'environnement Python, venv ou PATH."""
    candidates: List[Path] = []
    py_dir: Path = Path(sys.executable).resolve().parent
    candidates.extend([py_dir / "node.exe", py_dir / "node"])
    if search_root is not None:
        for base in (search_root, search_root.parent, search_root.parent.parent):
            for venv_name in (".venv", "venv"):
                candidates.extend([
                    base / venv_name / "Scripts" / "node.exe",
                    base / venv_name / "bin" / "node",
                ])
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    return shutil.which("node.exe") or shutil.which("node")


def truncate_diagnostic(text: str, max_chars: int = MAX_DIAG_CHARS) -> str:
    """Tronque un diagnostic trop long en conservant le début et la fin."""
    if len(text) <= max_chars:
        return text
    half: int = max_chars // 2
    omitted: int = len(text) - max_chars
    return f"{text[:half]}\n... [{omitted} caractères tronqués] ...\n{text[-half:]}"


def filter_suite_by_ids(
    suite: unittest.TestSuite, test_ids: List[str]
) -> unittest.TestSuite:
    """Filtre récursivement une TestSuite selon des identifiants ou noms."""
    if not test_ids:
        return suite
    targets = set(test_ids)
    filtered = unittest.TestSuite()
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            sub = filter_suite_by_ids(item, test_ids)
            if sub.countTestCases() > 0:
                filtered.addTest(sub)
        else:
            full_id: str = item.id()
            if full_id in targets or full_id.rsplit(".", 1)[-1] in targets:
                filtered.addTest(item)
    return filtered
def _resolve_discover_top_dir(start_dir: str, top_level_dir: str) -> str:
    """Retourne le parent de tests/ si tests est un package, sinon start_dir."""
    suite_root: str = os.path.dirname(os.path.abspath(start_dir))
    if os.path.isfile(os.path.join(start_dir, "__init__.py")):
        if os.path.normcase(suite_root) != os.path.normcase(os.path.abspath(top_level_dir)):
            return suite_root
        return top_level_dir
    return start_dir


def _format_suite_diagnostics(
    suite_label: str,
    total_run: int,
    failed_count: int,
    stream_output: str,
    caught: List[warnings.WarningMessage],
) -> str:
    """Formate les sections d'échecs et d'avertissements d'une suite unittest."""
    diag_parts: List[str] = []
    if failed_count > 0:
        diag_parts.append(
            f"=== ÉCHECS {suite_label} ({failed_count}/{total_run}) ===\n"
            f"{stream_output.strip()}"
        )
    if caught:
        warn_lines = [
            f"  - {w.category.__name__}: {w.message} "
            f"({os.path.basename(w.filename)}:{w.lineno})"
            for w in caught
        ]
        diag_parts.append(
            f"=== WARNINGS {suite_label} ({len(caught)}) ===\n"
            + "\n".join(warn_lines)
        )
    return "\n\n".join(diag_parts)


def _uses_gui_toolkit(filepath: str) -> bool:
    """Indique si un fichier de test importe tkinter ou gui_anonymizer."""
    try:
        content: str = Path(filepath).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return "tkinter" in content or "gui_anonymizer" in content or "gui_test_helpers" in content


def _run_worker_batch(
    test_files: List[str],
    effective_top: str,
    project_root: str,
    label: str,
    filter_json: str,
    cov_data_file: str,
) -> Tuple[int, int, str]:
    """Exécute un lot de fichiers test_*.py dans un sous-processus Python."""
    cmd: List[str] = [
        sys.executable, "-c", WORKER_SCRIPT,
        json.dumps(test_files), effective_top, project_root, label, filter_json, cov_data_file,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    payload = None
    for line in (proc.stdout or "").splitlines():
        if line.startswith("__WORKER_JSON__:"):
            payload = json.loads(line.split(":", 1)[1])
    if payload is not None:
        return int(payload["total"]), int(payload["failed"]), str(payload["diag"])
    if proc.returncode != 0:
        err_out: str = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        return 1, 1, f"=== CRASH {label} (rc={proc.returncode}) ===\n{err_out}"
    return 0, 0, ""
def _build_test_batches(start_dir: str, suite_label: str) -> List[Tuple[str, List[str]]]:
    """Regroupe les tests purs en 1 lot rapide et sépare chaque fichier GUI."""
    all_files: List[str] = sorted(
        os.path.join(start_dir, fn)
        for fn in os.listdir(start_dir)
        if fn.startswith("test_") and fn.endswith(".py")
    )
    core_files: List[str] = [f for f in all_files if not _uses_gui_toolkit(f)]
    gui_files: List[str] = [f for f in all_files if _uses_gui_toolkit(f)]
    batches: List[Tuple[str, List[str]]] = []
    if core_files:
        batches.append((f"{suite_label}/core ({len(core_files)} fichiers)", core_files))
    for gf in gui_files:
        batches.append((f"{suite_label}/{os.path.splitext(os.path.basename(gf))[0]}", [gf]))
    return batches


def run_unittest_suite(
    start_dir: str,
    top_level_dir: str,
    suite_label: str,
    test_filter: Optional[List[str]] = None,
    cov_data_file: Optional[str] = None,
) -> Tuple[int, int, str]:
    """Exécute les lots de tests en parallèle (max 3 workers pour 4 cœurs)."""
    if not os.path.isdir(start_dir):
        return 0, 0, ""
    batches = _build_test_batches(start_dir, suite_label)
    if not batches:
        return 0, 0, ""
    effective_top: str = _resolve_discover_top_dir(start_dir, top_level_dir)
    total_run, failed_count, diag_blocks = 0, 0, []
    filter_json: str = json.dumps(test_filter or [])
    with ThreadPoolExecutor(max_workers=3) as pool:
        futs = {
            pool.submit(_run_worker_batch, files, effective_top, top_level_dir, lbl, filter_json, cov_data_file or ""): lbl
            for lbl, files in batches
        }
        for done_idx, fut in enumerate(as_completed(futs), start=1):
            run_c, fail_c, diag = fut.result()
            print(f"[{done_idx}/{len(batches)}] {futs[fut]}", flush=True)
            total_run += run_c
            failed_count += fail_c
            if diag:
                diag_blocks.append(diag)
    return total_run, failed_count, "\n\n".join(diag_blocks)


def run_node_tests(
    tests_dir: str,
    suite_label: str,
    runner_fn: Callable = subprocess.run,
    v8_cov_dir: Optional[str] = None,
) -> Tuple[int, int, str]:
    """Exécute les fichiers *.test.js via node --test avec couverture V8."""
    if not os.path.isdir(tests_dir):
        return 0, 0, ""
    js_files: List[str] = sorted(
        os.path.join(tests_dir, f)
        for f in os.listdir(tests_dir)
        if f.endswith(".test.js")
    )
    if not js_files:
        return 0, 0, ""
    node_bin: Optional[str] = find_node_binary(Path(tests_dir))
    if not node_bin:
        return 0, 0, ""
    env = dict(os.environ)
    if v8_cov_dir:
        env["NODE_V8_COVERAGE"] = v8_cov_dir
    proc = runner_fn(
        [node_bin, "--test", *js_files],
        capture_output=True, text=True, env=env, check=False,
    )
    output: str = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    if proc.returncode != 0:
        return len(js_files), 1, f"=== ÉCHECS {suite_label} ===\n{output}"
    return len(js_files), 0, ""
