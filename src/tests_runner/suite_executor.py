# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Exécution isolée et parallèle par fichier des suites unittest et Node.js."""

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

MAX_DIAG_CHARS: int = 12000

_WORKER_SCRIPT: str = """
import io, json, os, sys, unittest, warnings
from tests_runner.function_test_adapter import discover_function_tests
from tests_runner.suite_executor import filter_suite_by_ids, _format_suite_diagnostics

test_file, eff_top, proj_root, label, filter_json, cov_base = sys.argv[1:7]
cov = None
if cov_base:
    import coverage
    cov = coverage.Coverage(data_file=f"{cov_base}.{os.getpid()}")
    cov.start()
src_dir = os.path.join(proj_root, "src")
for p in (os.path.dirname(os.path.abspath(test_file)), src_dir, proj_root):
    if p and os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)
loader = unittest.TestLoader()
suite = loader.discover(start_dir=os.path.dirname(test_file), pattern=os.path.basename(test_file), top_level_dir=eff_top)
fn_suite = discover_function_tests(os.path.dirname(test_file), eff_top)
for item in fn_suite:
    if test_file in getattr(item, "_testFunc", lambda: None).__code__.co_filename:
        suite.addTest(item)
targets = json.loads(filter_json)
if targets:
    suite = filter_suite_by_ids(suite, targets)
total = suite.countTestCases()
if total == 0:
    if cov is not None:
        cov.stop()
        cov.save()
    print("__WORKER_JSON__:" + json.dumps({"total": 0, "failed": 0, "diag": ""}))
    sys.exit(0)
stream = io.StringIO()
runner = unittest.TextTestRunner(stream=stream, verbosity=1)
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    res = runner.run(suite)
if cov is not None:
    cov.stop()
    cov.save()
failed = len(res.failures) + len(res.errors)
diag = _format_suite_diagnostics(label, total, failed, stream.getvalue(), caught)
print("__WORKER_JSON__:" + json.dumps({"total": total, "failed": failed, "diag": diag}))
"""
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
            short_name: str = full_id.rsplit(".", 1)[-1]
            if full_id in targets or short_name in targets:
                filtered.addTest(item)
    return filtered


def _resolve_discover_top_dir(start_dir: str, top_level_dir: str) -> str:
    """Retourne le parent de tests/ si tests est un package, sinon start_dir."""
    suite_root: str = os.path.dirname(os.path.abspath(start_dir))
    init_file: str = os.path.join(start_dir, "__init__.py")
    if os.path.isfile(init_file):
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


def _run_isolated_test_file(
    test_file: str,
    effective_top: str,
    project_root: str,
    label: str,
    filter_json: str,
    cov_data_file: str,
) -> Tuple[int, int, str]:
    """Exécute un unique fichier test_*.py dans un sous-processus Python."""
    cmd: List[str] = [
        sys.executable, "-c", _WORKER_SCRIPT,
        test_file, effective_top, project_root, label, filter_json, cov_data_file,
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
def run_unittest_suite(
    start_dir: str,
    top_level_dir: str,
    suite_label: str,
    test_filter: Optional[List[str]] = None,
    cov_data_file: Optional[str] = None,
) -> Tuple[int, int, str]:
    """Exécute chaque fichier test_*.py en parallèle dans des sous-processus isolés."""
    if not os.path.isdir(start_dir):
        return 0, 0, ""
    effective_top: str = _resolve_discover_top_dir(start_dir, top_level_dir)
    test_files: List[str] = sorted(
        os.path.join(start_dir, fn)
        for fn in os.listdir(start_dir)
        if fn.startswith("test_") and fn.endswith(".py")
    )
    if not test_files:
        return 0, 0, ""
    total_run, failed_count, diag_blocks = 0, 0, []
    filter_json: str = json.dumps(test_filter or [])
    workers: int = min(len(test_files), max(2, os.cpu_count() or 4))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        future_to_name = {
            pool.submit(
                _run_isolated_test_file, tf, effective_top, top_level_dir,
                f"{suite_label}/{os.path.splitext(os.path.basename(tf))[0]}",
                filter_json, cov_data_file or "",
            ): os.path.splitext(os.path.basename(tf))[0]
            for tf in test_files
        }
        for done_idx, fut in enumerate(as_completed(future_to_name), start=1):
            mod_name: str = future_to_name[fut]
            run_c, fail_c, diag = fut.result()
            print(f"[{done_idx}/{len(test_files)}] {mod_name}", flush=True)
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
