# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Exécution en direct des scripts E2E (ex. run_e2e_chromium.py)."""

import os
from pathlib import Path
import subprocess
import sys
from typing import Dict, List, Optional, Tuple

from tests_runner.display_formatter import (
    format_group_header,
    format_test_event,
)

def find_e2e_script(project_root: str) -> Optional[Path]:
    """Localise run_e2e_chromium.py à la racine ou dans tools/."""
    root = Path(project_root)
    for cand in (root / "run_e2e_chromium.py", root / "tools" / "run_e2e_chromium.py"):
        if cand.is_file():
            return cand
    return None

def run_e2e_suite(
    project_root: str,
    strict: bool = False,
    failed_collector: Optional[List[str]] = None,
) -> Tuple[int, int, str]:
    """Exécute run_e2e_chromium.py en streaming coloré."""
    script: Optional[Path] = find_e2e_script(project_root)
    if script is None:
        return 0, 0, ""
    print(format_group_header("E2E", script.name), flush=True)
    cmd: List[str] = [sys.executable, "-u", str(script)]
    if strict:
        cmd.append("--strict")
    env: Dict[str, str] = {
        **os.environ,
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUNBUFFERED": "1",
    }
    raw_lines: List[str] = []
    proc = subprocess.Popen(
        cmd, cwd=project_root, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
    )
    try:
        assert proc.stdout is not None
        for line in iter(proc.stdout.readline, ""):
            raw_lines.append(line)
            sys.stdout.write(line)
            sys.stdout.flush()
    finally:
        if proc.stdout is not None:
            proc.stdout.close()
    rc: int = int(proc.wait())
    status: str = "ok" if rc == 0 else "fail"
    print(format_test_event(1, 1, script.name, status), flush=True)
    if rc != 0:
        if failed_collector is not None:
            failed_collector.append(f"[E2E] {script.name}")
        return 1, 1, f"ÉCHECS E2E (1/1)\n{''.join(raw_lines).strip()}"
    return 1, 0, ""
