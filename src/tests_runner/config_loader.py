# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Chargement de la configuration [tool.tests-runner] depuis pyproject.toml."""

import ast
import json
import os
from pathlib import Path
import re
from typing import Any, Dict, List

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]


def _normalize_test_token(raw_item: str) -> str:
    """Convertit 'method (pkg.Cls)' ou un identifiant brut en nom exploitable."""
    clean: str = raw_item.strip()
    match = re.match(r"^([^\s(]+)\s*\(([^)]+)\)", clean)
    if match:
        return f"{match.group(2).strip()}.{match.group(1).strip()}"
    return clean


def parse_failed_tests_arg(raw_arg: str) -> List[str]:
    """Découpe les identifiants depuis CLI (JSON, |, virgule) ou l'environnement."""
    source: str = (
        raw_arg or os.environ.get("WATCH_CLIPBOARD_FAILED_TESTS", "")
    ).strip()
    if not source:
        return []
    if source.startswith("["):
        try:
            parsed = json.loads(source)
            if isinstance(parsed, list):
                return [
                    tok
                    for item in parsed
                    if (tok := _normalize_test_token(str(item)))
                ]
        except json.JSONDecodeError:
            pass
    sep_norm: str = source.replace("|", " ").replace(",", " ")
    return [
        tok
        for part in sep_norm.split()
        if (tok := _normalize_test_token(part))
    ]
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
        elif section == "tool.tests-runner.url_replacements":
            result.setdefault("url_replacements", {})[key] = val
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
        raw_txt: str = Path(pyproject_path).read_text(encoding="utf-8")
        return _parse_simple_toml(raw_txt)
    except Exception:
        return {}
