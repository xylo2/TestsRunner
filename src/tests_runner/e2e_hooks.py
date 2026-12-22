# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Exécution de hooks E2E conditionnels par suite ([tool.tests-runner.e2e_hooks])."""

import os
from pathlib import Path
import shlex
import sys
from typing import Any, Dict, List, Optional, Tuple

from tests_runner.display_formatter import (
    format_group_header,
    format_test_event,
)
from tests_runner.e2e_runner import (
    format_e2e_failure_report,
    is_e2e_skipped_output,
    stream_e2e_process,
)


def get_suite_e2e_hooks(config: Dict[str, Any]) -> Dict[str, str]:
    """Retourne le dictionnaire {suite_label: commande_e2e} configuré."""
    raw: Any = config.get("e2e_hooks", {})
    if not isinstance(raw, dict):
        return {}
    return {
        str(k).strip(): str(v).strip()
        for k, v in raw.items()
        if str(k).strip() and str(v).strip()
    }


def _build_hook_command(
    project_root: str, raw_cmd: str, strict: bool
) -> Tuple[Optional[str], List[str]]:
    """Construit la commande Python pour exécuter le script E2E du hook."""
    parts: List[str] = shlex.split(raw_cmd, posix=(os.name != "nt"))
    if not parts:
        return None, []
    root = Path(project_root)
    rel_script: str = parts[0].strip("\"'")
    script_path: Path = Path(rel_script)
    if not script_path.is_absolute():
        script_path = (root / script_path).resolve()
    if not script_path.is_file():
        return None, []
    cmd: List[str] = [sys.executable, "-u", str(script_path), *parts[1:]]
    if strict and "--strict" not in cmd:
        cmd.append("--strict")
    return script_path.name, cmd


def run_e2e_hook_command(
    project_root: str,
    suite_label: str,
    raw_cmd: str,
    strict: bool = False,
    failed_collector: Optional[List[str]] = None,
) -> Tuple[int, int, str]:
    """Exécute un hook E2E de suite en streaming coloré."""
    script_name, cmd = _build_hook_command(project_root, raw_cmd, strict)
    if not script_name:
        if strict:
            msg: str = f"Script E2E introuvable pour {suite_label} : {raw_cmd}"
            if failed_collector is not None:
                failed_collector.append(f"[E2E:{suite_label}] {raw_cmd}")
            return 1, 1, f"ÉCHECS E2E ({suite_label})\n{msg}"
        return 0, 0, ""
    print(format_group_header(f"E2E ({suite_label})", script_name), flush=True)
    rc, output = stream_e2e_process(cmd, project_root)
    event_name: str = f"{suite_label} ({script_name})"
    if rc == 0 and is_e2e_skipped_output(output):
        print(
            format_test_event(1, 1, event_name, "skip", "environnement absent"),
            flush=True,
        )
        return 0, 0, ""
    print(format_test_event(1, 1, event_name, "ok" if rc == 0 else "fail"), flush=True)
    if rc != 0:
        if failed_collector is not None:
            failed_collector.append(f"[E2E:{suite_label}] {script_name}")
        return 1, 1, format_e2e_failure_report(event_name, output)
    return 1, 0, ""
