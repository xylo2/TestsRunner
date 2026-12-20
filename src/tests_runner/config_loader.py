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


def _merge_multiline_arrays(text: str) -> List[str]:
    """Fusionne les déclarations de tableaux TOML multi-lignes en une ligne."""
    merged: List[str] = []
    acc: str = ""
    depth: int = 0
    for raw_line in text.splitlines():
        head_part, _, _ = raw_line.partition("#")
        line: str = head_part.strip()
        if not line:
            continue
        if depth > 0:
            acc = f"{acc} {line}"
            depth += line.count("[") - line.count("]")
            if depth <= 0:
                merged.append(acc)
                acc = ""
                depth = 0
            continue
        if "=" in line and line.count("[") > line.count("]"):
            acc = line
            depth = line.count("[") - line.count("]")
        else:
            merged.append(line)
    if acc:
        merged.append(acc)
    return merged


def _parse_scalar_or_list(raw_val: str) -> Any:
    """Convertit une valeur TOML scalaire ou liste en objet Python."""
    if raw_val.lower() in ("true", "false"):
        return raw_val.lower() == "true"
    cleaned: str = re.sub(r",\s*\]", "]", raw_val)
    try:
        return ast.literal_eval(cleaned)
    except (ValueError, SyntaxError):
        return raw_val.strip("\"'")


def _parse_simple_toml(text: str) -> Dict[str, Any]:
    """Parse minimaliste de [tool.tests-runner] pour Python < 3.11."""
    result: Dict[str, Any] = {}
    section: str = ""
    for line in _merge_multiline_arrays(text):
        if line.startswith("[") and line.endswith("]"):
            section = line.lstrip("[").rstrip("]").strip()
            continue
        if "=" not in line:
            continue
        key_raw, _, val_part = line.partition("=")
        key: str = key_raw.strip().strip("\"'")
        val: Any = _parse_scalar_or_list(val_part.strip())
        if section == "tool.tests-runner":
            result[key] = val
        elif section == "tool.tests-runner.canonical_domains":
            result.setdefault("canonical_domains", {})[key] = val
        elif section == "tool.tests-runner.url_replacements":
            result.setdefault("url_replacements", {})[key] = val
    return result


def read_full_toml(pyproject_path: str) -> Dict[str, Any]:
    """Lit un fichier pyproject.toml complet via tomllib si disponible."""
    if not os.path.isfile(pyproject_path):
        return {}
    try:
        if tomllib is not None:
            with open(pyproject_path, "rb") as f_in:
                return dict(tomllib.load(f_in))
        raw_txt: str = Path(pyproject_path).read_text(encoding="utf-8")
        return {"tool": {"tests-runner": _parse_simple_toml(raw_txt)}}
    except Exception:
        return {}


def load_project_config(project_root: str) -> Dict[str, Any]:
    """Charge la section [tool.tests-runner] du pyproject.toml si présente."""
    pyproject_path: str = os.path.join(project_root, "pyproject.toml")
    data: Dict[str, Any] = read_full_toml(pyproject_path)
    section = data.get("tool", {}).get("tests-runner", {})
    return dict(section) if isinstance(section, dict) else {}
