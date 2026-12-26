# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Exécution et filtrage des suites de tests Python et Node.js."""

import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Callable, Dict, List, Optional, Tuple

from tests_runner.display_formatter import (
    format_group_header,
    format_test_event,
)
from tests_runner.suite_delegates import (
    run_node_cmd,
    run_node_tests,
    run_python_suite,
    run_unittest_suite,
)
from tests_runner.suite_helpers import (
    _format_suite_diagnostics,
    collect_suite_files,
    filter_suite_by_ids,
    find_node_binary,
    truncate_diagnostic,
)

__all__ = [
    "SuiteExecutor",
    "_format_suite_diagnostics",
    "filter_suite_by_ids",
    "run_node_tests",
    "run_python_suite",
    "run_unittest_suite",
    "truncate_diagnostic",
]


class SuiteExecutor:
    """Exécuteur unifié de suites de tests Python et Node.js."""

    def __init__(self, project_root: str) -> None:
        """Initialise l'exécuteur et la liste des échecs rencontrés."""
        self.project_root: str = os.path.abspath(project_root)
        self.failed_names: List[str] = []

    @staticmethod
    def _isolated_popen_kwargs() -> Dict[str, Any]:
        """Retourne les drapeaux Popen isolant les signaux console."""
        if os.name != "nt":
            return {"stdin": subprocess.DEVNULL}
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        new_grp = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        return {"stdin": subprocess.DEVNULL, "creationflags": no_win | new_grp}

    @staticmethod
    def _kill_process_tree(proc: subprocess.Popen[str]) -> None:
        """Termine le processus worker et toute sa descendance."""
        if os.name == "nt" and getattr(proc, "pid", None):
            no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                timeout=5.0,
                creationflags=no_win,
            )
        else:
            proc.kill()

    def _stream_worker_process(
        self,
        proc: subprocess.Popen[str],
        progress_cb: Optional[Callable[[str], None]],
        label: str,
    ) -> Tuple[Dict[str, Any], List[str]]:
        """Lit stdout du worker isolé et diffuse chaque test formaté."""
        worker_res: Dict[str, Any] = {"total": 0, "failed": 0, "diag": ""}
        raw_lines: List[str] = []
        idx, total = 0, 0
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                if line.startswith("__TOTAL__:"):
                    total = int(line[len("__TOTAL__:") :].strip() or 0)
                elif line.startswith("__EVENT__:"):
                    idx += 1
                    ev = json.loads(line[len("__EVENT__:") :].strip())
                    name = str(ev.get("name", ""))
                    status = str(ev.get("status", "ok"))
                    if status == "fail":
                        self.failed_names.append(f"[{label}] {name}")
                    if progress_cb is not None:
                        progress_cb(name)
                    else:
                        det = str(ev.get("detail", ""))
                        msg = format_test_event(idx, total, name, status, det)
                        print(msg, flush=True)
                elif line.startswith("__WORKER_JSON__:"):
                    raw_j = line[len("__WORKER_JSON__:") :].strip()
                    worker_res = json.loads(raw_j)
                else:
                    raw_lines.append(line)
            proc.wait(timeout=120)
        finally:
            if proc.stdout is not None:
                proc.stdout.close()
        return worker_res, raw_lines

    def _spawn_unittest_worker(
        self,
        targets: List[str],
        eff_top: str,
        label: str,
        test_ids: Optional[List[str]],
        cov_data_file: Optional[str],
        cov_sources: Optional[List[str]],
    ) -> subprocess.Popen[str]:
        """Démarre le sous-processus worker isolé `python -m tests_runner.worker`."""
        runner_src: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        prev_py_path: str = os.environ.get("PYTHONPATH", "")
        merged_py_path: str = (
            f"{runner_src}{os.pathsep}{prev_py_path}" if prev_py_path else runner_src
        )
        cmd: List[str] = [
            sys.executable,
            "-u",
            "-m",
            "tests_runner.worker",
            json.dumps(targets),
            eff_top,
            self.project_root,
            label,
            json.dumps(test_ids or []),
            cov_data_file or "",
            json.dumps(cov_sources or []),
        ]
        env = {
            **os.environ,
            "PYTHONPATH": merged_py_path,
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
            "WATCH_CLIPBOARD_SKIP_STOP": "1",
        }
        return subprocess.Popen(
            cmd,
            cwd=self.project_root,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            **self._isolated_popen_kwargs(),
        )

    def run_unittest_suite(
        self,
        tests_dir: str,
        top_level_dir: Optional[str] = None,
        label: str = "python",
        progress_cb: Optional[Callable[[str], None]] = None,
        test_ids: Optional[List[str]] = None,
        cov_data_file: Optional[str] = "",
        cov_sources: Optional[List[str]] = None,
        test_files: Optional[List[str]] = None,
    ) -> Tuple[int, int, str]:
        """Exécute les tests Python dans un sous-processus isolé."""
        eff_top = os.path.abspath(top_level_dir or self.project_root)
        targets = collect_suite_files(tests_dir, test_files, "test_", ".py")
        if not targets:
            return 0, 0, ""
        hdr = format_group_header(f"{label}/core", f"{len(targets)} fichiers")
        print(hdr, flush=True)
        proc = self._spawn_unittest_worker(
            targets, eff_top, label, test_ids, cov_data_file, cov_sources
        )
        try:
            worker_res, raw_lines = self._stream_worker_process(
                proc, progress_cb, label
            )
        except Exception as exc:
            self._kill_process_tree(proc)
            return 1, 1, f"ÉCHECS {label} (1/1)\nErreur worker isolé : {exc}"
        diag: str = str(worker_res.get("diag", ""))
        if not diag and (int(worker_res.get("failed", 0)) > 0 or proc.returncode != 0):
            diag = "".join(raw_lines)
        return int(worker_res["total"]), int(worker_res["failed"]), diag

    def _stream_node_process(
        self,
        proc: subprocess.Popen[str],
        progress_cb: Optional[Callable[[str], None]],
        label: str,
    ) -> str:
        """Lit node --test, colore/numérote et collecte les échecs."""
        raw_lines: List[str] = []
        idx: int = 0
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                raw_lines.append(line)
                clean = line.strip()
                if clean.startswith("✔ ") or clean.startswith("✖ "):
                    is_fail = clean.startswith("✖ ")
                    t_name = clean[2:].split(" (", 1)[0].strip()
                    if is_fail and t_name == "failing tests:":
                        continue
                    idx += 1
                    if is_fail:
                        entry = f"[{label}] {t_name}"
                        if entry not in self.failed_names:
                            self.failed_names.append(entry)
                    if progress_cb is not None:
                        progress_cb(t_name)
                    else:
                        st = "fail" if is_fail else "ok"
                        print(format_test_event(idx, 0, t_name, st), flush=True)
            proc.wait(timeout=120)
        finally:
            if proc.stdout is not None:
                proc.stdout.close()
        return "".join(raw_lines)

    def run_node_suite(
        self,
        tests_dir: str,
        label: str = "node",
        progress_cb: Optional[Callable[[str], None]] = None,
        test_name_pattern: Optional[str] = None,
        node_v8_cov_dir: Optional[str] = "",
        test_files: Optional[List[str]] = None,
    ) -> Tuple[int, int, str]:
        """Exécute les fichiers *.test.js via `node --test`."""
        targets = (
            collect_suite_files(tests_dir, test_files, "", ".test.js")
            if os.path.isdir(tests_dir)
            else []
        )
        if not targets:
            return 0, 0, ""
        print(format_group_header(label, f"{len(targets)} fichiers"), flush=True)
        node_bin = find_node_binary(Path(self.project_root)) or "node"
        extra = ["--test-name-pattern", test_name_pattern] if test_name_pattern else []
        cmd = [node_bin, "--test", "--test-reporter=spec", *extra, *targets]
        env = {**os.environ, "PYTHONUTF8": "1"}
        if node_v8_cov_dir:
            env["NODE_V8_COVERAGE"] = node_v8_cov_dir
        return run_node_cmd(self, cmd, env, label, progress_cb)
