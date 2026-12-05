# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Exécution hybride rapide et isolée (GUI) des suites de tests."""

import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from typing import Callable, List, Optional, Tuple

from tests_runner.suite_helpers import (
    MAX_DIAG_CHARS,
    _format_suite_diagnostics,
    filter_suite_by_ids,
    find_node_binary,
    truncate_diagnostic,
)
from tests_runner.worker_script import WORKER_SCRIPT

STALL_TIMEOUT_SEC: float = 30.0
_PRINT_LOCK = threading.Lock()


def _resolve_discover_top_dir(start_dir: str, top_level_dir: str) -> str:
    """Retourne le parent de tests/ si tests est un package, sinon start_dir."""
    suite_root: str = os.path.dirname(os.path.abspath(start_dir))
    if os.path.isfile(os.path.join(start_dir, "__init__.py")):
        if os.path.normcase(suite_root) != os.path.normcase(os.path.abspath(top_level_dir)):
            return suite_root
        return top_level_dir
    return start_dir


def _uses_gui_toolkit(filepath: str) -> bool:
    """Vérifie via AST si le fichier importe réellement tkinter ou gui_anonymizer."""
    try:
        tree = ast.parse(Path(filepath).read_text(encoding="utf-8", errors="replace"))
    except (OSError, SyntaxError):
        return False
    gui_mods = {"tkinter", "gui_anonymizer", "tests.gui_test_helpers"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name.split(".")[0] in gui_mods for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and node.module and (node.module in gui_mods or node.module.startswith("tkinter")):
            return True
    return False
def _watch_worker_stall(
    proc: subprocess.Popen, state: dict, stop_evt: threading.Event
) -> None:
    """Interrompt le worker si un test reste figé au-delà de STALL_TIMEOUT_SEC."""
    while not stop_evt.wait(1.0):
        if time.monotonic() - float(state["last_ts"]) > STALL_TIMEOUT_SEC:
            state["timed_out"] = True
            proc.kill()
            return


def _drain_worker_stream(proc: subprocess.Popen, state: dict) -> Tuple[Optional[dict], List[str]]:
    """Lit la sortie stdout d'un worker en fermant proprement le flux."""
    payload: Optional[dict] = None
    raw_lines: List[str] = []
    if proc.stdout is None:
        return payload, raw_lines
    with proc.stdout:
        for line in proc.stdout:
            state["last_ts"] = time.monotonic()
            clean: str = line.rstrip("\r\n")
            if clean.startswith("__WORKER_JSON__:"):
                payload = json.loads(clean.split(":", 1)[1])
            elif clean.startswith("__PROGRESS__:"):
                state["current"] = clean.split(":", 1)[1]
                with _PRINT_LOCK:
                    print(f"  -> {state['current']}", flush=True)
            else:
                raw_lines.append(clean)
    return payload, raw_lines


def _run_worker_batch(
    test_files: List[str], effective_top: str, project_root: str,
    label: str, filter_json: str, cov_data_file: str, sources_json: str,
) -> Tuple[int, int, str]:
    """Exécute un lot de fichiers et diffuse chaque test en direct avec timeout."""
    cmd: List[str] = [
        sys.executable, "-u", "-c", WORKER_SCRIPT,
        json.dumps(test_files), effective_top, project_root, label,
        filter_json, cov_data_file, sources_json,
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    state: dict = {"last_ts": time.monotonic(), "current": label, "timed_out": False}
    stop_evt = threading.Event()
    threading.Thread(target=_watch_worker_stall, args=(proc, state, stop_evt), daemon=True).start()
    try:
        payload, raw_lines = _drain_worker_stream(proc, state)
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        state["timed_out"] = True
    finally:
        stop_evt.set()
    if state["timed_out"]:
        return 1, 1, f"=== TIMEOUT {label} (> {STALL_TIMEOUT_SEC:.0f}s sur {state['current']}) ==="
    if payload is not None:
        return int(payload["total"]), int(payload["failed"]), str(payload["diag"])
    if proc.returncode != 0:
        return 1, 1, f"=== CRASH {label} (rc={proc.returncode}) ===\n" + "\n".join(raw_lines)
    return 0, 0, ""
def _build_test_batches(start_dir: str, suite_label: str) -> List[Tuple[str, List[str]]]:
    """Sépare les tests purs en 1 lot et regroupe tous les tests GUI en 1 seul worker."""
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
    if gui_files:
        batches.append((f"{suite_label}/gui ({len(gui_files)} fichiers)", gui_files))
    return batches


def run_unittest_suite(
    start_dir: str,
    top_level_dir: str,
    suite_label: str,
    test_filter: Optional[List[str]] = None,
    cov_data_file: Optional[str] = None,
    cov_sources: Optional[List[str]] = None,
) -> Tuple[int, int, str]:
    """Exécute les lots core et gui en parallèle (2 workers max)."""
    if not os.path.isdir(start_dir):
        return 0, 0, ""
    batches = _build_test_batches(start_dir, suite_label)
    if not batches:
        return 0, 0, ""
    effective_top: str = _resolve_discover_top_dir(start_dir, top_level_dir)
    total_run, failed_count, diag_blocks = 0, 0, []
    filter_json: str = json.dumps(test_filter or [])
    sources_json: str = json.dumps(cov_sources or [])
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = {
            pool.submit(
                _run_worker_batch, files, effective_top, top_level_dir,
                lbl, filter_json, cov_data_file or "", sources_json,
            ): lbl
            for lbl, files in batches
        }
        for done_idx, fut in enumerate(as_completed(futs), start=1):
            run_c, fail_c, diag = fut.result()
            with _PRINT_LOCK:
                print(f"[{done_idx}/{len(batches)}] {futs[fut]}", flush=True)
            total_run += run_c
            failed_count += fail_c
            if diag:
                diag_blocks.append(diag)
    return total_run, failed_count, "\n\n".join(diag_blocks)


def _select_matching_js_files(js_files: List[str], test_filter: List[str]) -> List[str]:
    """Filtre les fichiers *.test.js par nom de fichier ou contenu correspondant."""
    matched: List[str] = []
    for jf in js_files:
        base_low: str = os.path.basename(jf).lower()
        norm_jf: str = jf.replace("\\", "/").lower()
        if any(
            tok.lower().endswith(".test.js")
            and (norm_jf.endswith(tok.replace("\\", "/").lower()) or base_low == os.path.basename(tok).lower())
            for tok in test_filter
        ):
            matched.append(jf)
            continue
        try:
            content: str = Path(jf).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if any(tok in content for tok in test_filter if not tok.lower().endswith(".test.js")):
            matched.append(jf)
    return matched


def _build_node_test_cmd(
    node_bin: str, js_files: List[str], test_filter: Optional[List[str]]
) -> List[str]:
    """Construit la commande node --test avec filtre éventuel sur les noms de tests."""
    cmd: List[str] = [node_bin, "--test"]
    if test_filter:
        import re as _re
        name_tokens: List[str] = [
            t for t in test_filter if t and not t.lower().endswith(".test.js")
        ]
        pattern: str = "|".join(_re.escape(t) for t in name_tokens)
        if pattern:
            cmd.extend(["--test-name-pattern", pattern])
    cmd.extend(js_files)
    return cmd


def run_node_tests(
    tests_dir: str,
    suite_label: str,
    runner_fn: Callable = subprocess.run,
    v8_cov_dir: Optional[str] = None,
    test_filter: Optional[List[str]] = None,
) -> Tuple[int, int, str]:
    """Exécute les fichiers *.test.js via node --test avec filtrage et couverture V8."""
    if not os.path.isdir(tests_dir):
        return 0, 0, ""
    js_files: List[str] = sorted(
        os.path.join(tests_dir, f) for f in os.listdir(tests_dir) if f.endswith(".test.js")
    )
    if test_filter:
        js_files = _select_matching_js_files(js_files, test_filter)
    node_bin: Optional[str] = find_node_binary(Path(tests_dir)) if js_files else None
    if not node_bin:
        return 0, 0, ""
    env = dict(os.environ)
    if v8_cov_dir:
        env["NODE_V8_COVERAGE"] = v8_cov_dir
    cmd: List[str] = _build_node_test_cmd(node_bin, js_files, test_filter)
    proc = runner_fn(cmd, capture_output=True, text=True, env=env, check=False)
    output: str = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    if proc.returncode != 0:
        return len(js_files), 1, f"=== ÉCHECS {suite_label} ===\n{output}"
    return len(js_files), 0, ""


__all__ = [
    "MAX_DIAG_CHARS",
    "_format_suite_diagnostics",
    "filter_suite_by_ids",
    "find_node_binary",
    "run_node_tests",
    "run_unittest_suite",
    "truncate_diagnostic",
]
