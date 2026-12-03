# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Chargement de la configuration [tool.tests-runner] depuis pyproject.toml."""

import ast
import os
from pathlib import Path
from typing import Any, Dict, List

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]


def parse_failed_tests_arg(raw_arg: str) -> List[str]:
    """Découpe une chaîne d'identifiants séparés par virgules ou espaces."""
    if not raw_arg:
        return []
    return [tok.strip() for tok in raw_arg.replace(",", " ").split() if tok.strip()]


def _parse_simple_toml(text: str) -> Dict[str, Any]:
    """Parse minimaliste de [tool.tests-runner] pour Python < 3.11."""
    result: Dict[str, Any] = {}
    section: str = ""
    for raw_line in text.splitlines():
        head_part, _, _ = raw_line.partition("#")
        line: str = head_part.strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line.lstrip("[").rstrip("]").strip()
            continue
        if "=" not in line:
            continue
        key_raw, _, val_part = line.partition("=")
        key: str = key_raw.strip().strip("\"'")
        raw_val: str = val_part.strip()
        if raw_val.lower() in ("true", "false"):
            val: Any = raw_val.lower() == "true"
        else:
            try:
                val = ast.literal_eval(raw_val)
            except (ValueError, SyntaxError):
                val = raw_val.strip("\"'")
        if section == "tool.tests-runner":
            result[key] = val
        elif section == "tool.tests-runner.canonical_domains":
            result.setdefault("canonical_domains", {})[key] = val
    return result


def load_project_config(project_root: str) -> Dict[str, Any]:
    """Charge la section [tool.tests-runner] du pyproject.toml si présente."""
    pyproject_path: str = os.path.join(project_root, "pyproject.toml")
    if not os.path.isfile(pyproject_path):
        return {}
    try:
        if tomllib is not None:
            with open(pyproject_path, "rb") as f_in:
                data = tomllib.load(f_in)
            return dict(data.get("tool", {}).get("tests-runner", {}))
        return _parse_simple_toml(Path(pyproject_path).read_text(encoding="utf-8"))
    except Exception:
        return {}
