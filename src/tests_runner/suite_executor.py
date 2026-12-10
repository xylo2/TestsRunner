# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Exécution et filtrage des suites de tests Python et Node.js."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Callable, Dict, List, Optional, Tuple

from tests_runner.suite_helpers import (
    _format_suite_diagnostics,
    filter_suite_by_ids,
    find_node_binary,
    truncate_diagnostic,
)
from tests_runner.worker_script import WORKER_SCRIPT

__all__ = [
    "SuiteExecutor", "_format_suite_diagnostics", "filter_suite_by_ids",
    "run_node_tests", "run_python_suite", "run_unittest_suite",
    "truncate_diagnostic",
]

class SuiteExecutor:
    """Exécuteur unifié de suites de tests Python et Node.js."""

    def __init__(self, project_root: str) -> None:
        """Initialise l'exécuteur avec la racine du projet testé."""
        self.project_root: str = os.path.abspath(project_root)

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
                capture_output=True, timeout=5.0, creationflags=no_win,
            )
        else:
            proc.kill()

    def _stream_worker_process(
        self, proc: subprocess.Popen[str],
        progress_cb: Optional[Callable[[str], None]],
    ) -> Tuple[Dict[str, Any], List[str]]:
        """Lit stdout du worker isolé et diffuse la progression."""
        worker_res: Dict[str, Any] = {"total": 0, "failed": 0, "diag": ""}
        raw_lines: List[str] = []
        idx: int = 0
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                if line.startswith("__PROGRESS__:"):
                    idx += 1
                    t_name: str = line[len("__PROGRESS__:"):].strip()
                    if progress_cb is not None:
                        progress_cb(t_name)
                    else:
                        print(f"[{idx}] {t_name}", flush=True)
                elif line.startswith("__WORKER_JSON__:"):
                    worker_res = json.loads(line[len("__WORKER_JSON__:"):].strip())
                else:
                    raw_lines.append(line)
            proc.wait(timeout=120)
        finally:
            if proc.stdout is not None:
                proc.stdout.close()
        return worker_res, raw_lines
    def run_unittest_suite(
        self, tests_dir: str, top_level_dir: Optional[str] = None,
        label: str = "python", progress_cb: Optional[Callable[[str], None]] = None,
        test_ids: Optional[List[str]] = None, cov_data_file: Optional[str] = "",
        cov_sources: Optional[List[str]] = None,
        test_files: Optional[List[str]] = None,
    ) -> Tuple[int, int, str]:
        """Exécute les tests Python dans un sous-processus isolé."""
        eff_top: str = os.path.abspath(top_level_dir or self.project_root)
        target_files: List[str] = [os.path.abspath(f) for f in test_files] if test_files else [
            os.path.join(tests_dir, f) for f in sorted(os.listdir(tests_dir))
            if f.startswith("test_") and f.endswith(".py")
        ]
        if not target_files:
            return 0, 0, ""
        print(f"{label}/core ({len(target_files)} fichiers)", flush=True)
        cmd: List[str] = [
            sys.executable, "-u", "-c", WORKER_SCRIPT, json.dumps(target_files),
            eff_top, self.project_root, label, json.dumps(test_ids or []),
            cov_data_file or "", json.dumps(cov_sources or []),
        ]
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "WATCH_CLIPBOARD_SKIP_STOP": "1"}
        proc = subprocess.Popen(
            cmd, cwd=self.project_root, env=env, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", **self._isolated_popen_kwargs(),
        )
        try:
            worker_res, raw_lines = self._stream_worker_process(proc, progress_cb)
        except Exception as exc:
            self._kill_process_tree(proc)
            return 1, 1, f"ÉCHECS {label} (1/1)\nErreur worker isolé : {exc}"
        diag: str = str(worker_res["diag"]) or "".join(raw_lines)
        return int(worker_res["total"]), int(worker_res["failed"]), diag

    def _stream_node_process(
        self, proc: subprocess.Popen[str],
        progress_cb: Optional[Callable[[str], None]],
    ) -> str:
        """Lit la sortie de `node --test` et notifie la progression."""
        raw_lines: List[str] = []
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                raw_lines.append(line)
                clean: str = line.strip()
                if progress_cb is not None and (clean.startswith("✔ ") or clean.startswith("✖ ")):
                    progress_cb(clean[2:].split(" (", 1)[0].strip())
            proc.wait(timeout=120)
        finally:
            if proc.stdout is not None:
                proc.stdout.close()
        return "".join(raw_lines)

    @staticmethod
    def _parse_node_spec_output(output: str) -> Tuple[int, int]:
        """Extrait le nombre total et le nombre d'échecs depuis Node."""
        total, failed = 0, 0
        for line in output.splitlines():
            clean: str = line.strip()
            m_tests = re.match(r"^(?:ℹ\s+)?tests\s+(\d+)$", clean)
            if m_tests:
                total = int(m_tests.group(1))
            m_fail = re.match(r"^(?:ℹ\s+)?fail\s+(\d+)$", clean)
            if m_fail:
                failed = int(m_fail.group(1))
        return total, failed
    def _launch_node_cmd(
        self, cmd: List[str], env: Dict[str, str], label: str,
        progress_cb: Optional[Callable[[str], None]],
    ) -> Tuple[int, int, str]:
        """Lance le sous-processus Node.js et analyse sa sortie."""
        proc: Optional[subprocess.Popen[str]] = None
        try:
            proc = subprocess.Popen(
                cmd, cwd=self.project_root, env=env, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                errors="replace", **self._isolated_popen_kwargs(),
            )
            combined: str = self._stream_node_process(proc, progress_cb)
        except Exception as exc:
            if proc is not None:
                self._kill_process_tree(proc)
            return 1, 1, f"ÉCHECS {label} (1/1)\nErreur exécution Node.js : {exc}"
        total, failed = self._parse_node_spec_output(combined)
        if failed == 0 and proc.returncode != 0:
            failed, total = 1, max(total, 1)
        if failed == 0:
            return total, 0, ""
        return total, failed, f"ÉCHECS {label} ({failed}/{total})\n{combined.strip()}"

    def run_node_suite(
        self, tests_dir: str, label: str = "node",
        progress_cb: Optional[Callable[[str], None]] = None,
        test_name_pattern: Optional[str] = None,
        node_v8_cov_dir: Optional[str] = "",
        test_files: Optional[List[str]] = None,
    ) -> Tuple[int, int, str]:
        """Exécute les fichiers *.test.js via `node --test`."""
        if not os.path.isdir(tests_dir):
            return 0, 0, ""
        target_files: List[str] = [os.path.abspath(f) for f in test_files] if test_files else [
            os.path.join(tests_dir, f) for f in sorted(os.listdir(tests_dir)) if f.endswith(".test.js")
        ]
        if not target_files:
            return 0, 0, ""
        node_bin: str = find_node_binary(Path(self.project_root)) or "node"
        extra: List[str] = ["--test-name-pattern", test_name_pattern] if test_name_pattern else []
        cmd: List[str] = [node_bin, "--test", "--test-reporter=spec", *extra, *target_files]
        env = {**os.environ, "PYTHONUTF8": "1", **({"NODE_V8_COVERAGE": node_v8_cov_dir} if node_v8_cov_dir else {})}
        return self._launch_node_cmd(cmd, env, label, progress_cb)

def run_unittest_suite(
    tests_dir: str, top_level_dir: Optional[str] = None, label: str = "python",
    test_filter: Optional[List[str]] = None, cov_data_file: Optional[str] = "",
    cov_sources: Optional[List[str]] = None,
) -> Tuple[int, int, str]:
    """Exécute la suite unittest dans un worker isolé."""
    proj_root: str = os.path.abspath(top_level_dir or os.path.dirname(os.path.abspath(tests_dir)))
    return SuiteExecutor(proj_root).run_unittest_suite(
        tests_dir, top_level_dir=top_level_dir, label=label,
        test_ids=test_filter, cov_data_file=cov_data_file, cov_sources=cov_sources,
    )

def run_python_suite(tests_dir: str, top_level_dir: Optional[str] = None, label: str = "python") -> Tuple[int, int, str]:
    """Compatibilité ascendante : exécute une suite unittest sans couverture."""
    return run_unittest_suite(tests_dir, top_level_dir=top_level_dir, label=label)

def _file_matches_filter(filepath: str, tokens: List[str]) -> bool:
    """Vérifie si le nom ou le contenu d'un fichier JS correspond au filtre."""
    if any(t in os.path.basename(filepath) for t in tokens):
        return True
    with open(filepath, "r", encoding="utf-8", errors="replace") as f_in:
        content: str = f_in.read()
    return any(t in content for t in tokens)

def run_node_tests(
    tests_dir: str, label: str = "node", test_filter: Optional[List[str]] = None,
    v8_cov_dir: Optional[str] = "", runner_fn: Optional[Callable[..., Any]] = None,
) -> Tuple[int, int, str]:
    """Exécute une suite Node.js via SuiteExecutor."""
    pattern: Optional[str] = "|".join(re.escape(t) for t in test_filter) if test_filter else None
    if runner_fn is not None:
        node_bin = find_node_binary(Path(tests_dir).resolve().parent)
        if not node_bin or not os.path.isdir(tests_dir):
            return 0, 0, ""
        files = [os.path.join(tests_dir, f) for f in sorted(os.listdir(tests_dir)) if f.endswith(".test.js")]
        if test_filter:
            files = [f for f in files if _file_matches_filter(f, test_filter)]
        if not files:
            return 0, 0, ""
        cmd: List[str] = [node_bin, "--test", *(["--test-name-pattern", pattern] if pattern else []), *files]
        res = runner_fn(cmd, capture_output=True, text=True)
        return (len(files), 0, "") if res.returncode == 0 else (len(files), 1, f"ÉCHECS {label}\n{res.stderr}")
    return SuiteExecutor(os.path.dirname(os.path.abspath(tests_dir))).run_node_suite(
        tests_dir, label=label, test_name_pattern=pattern, node_v8_cov_dir=v8_cov_dir,
    )
