# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Calcul et formatage de la couverture V8 Node.js sans dépendance."""

import json
import os
from pathlib import Path
import re
from typing import Dict, List, Set, Tuple
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

from tests_runner.coverage_report import format_line_ranges


def _collect_js_code_lines(text: str) -> Tuple[List[int], Set[int]]:
    """Retourne les offsets de début et numéros de lignes de code."""
    starts: List[int] = [0]
    for match in re.finditer(r"\n", text):
        starts.append(match.end())
    code_lines: Set[int] = set()
    for idx, off in enumerate(starts):
        end_off: int = starts[idx + 1] if idx + 1 < len(starts) else len(text)
        ln_txt: str = text[off:end_off].strip()
        if (
            ln_txt
            and not ln_txt.startswith(("//", "/*", "*"))
            and ln_txt not in ("{", "}", "});", ");")
        ):
            code_lines.add(idx + 1)
    return starts, code_lines


def _extract_missed_lines(
    script_data: dict,
    line_starts: List[int],
    code_lines: Set[int],
    text_len: int,
) -> Set[int]:
    """Identifie les lignes exécutables non couvertes dans un script V8."""
    missed: Set[int] = set()
    for fn_cov in script_data.get("functions", []):
        for rng in fn_cov.get("ranges", []):
            if rng.get("count", 0) != 0:
                continue
            s_off: int = rng.get("startOffset", 0)
            e_off: int = rng.get("endOffset", 0)
            for ln_no in code_lines:
                off: int = line_starts[ln_no - 1]
                end_off: int = (
                    line_starts[ln_no] if ln_no < len(line_starts) else text_len
                )
                if end_off > s_off and off < e_off:
                    missed.add(ln_no)
    return missed


def _file_url_to_local_path(raw_url: str) -> str:
    """Convertit une URL file:// en chemin local normalisé."""
    parsed = urlparse(raw_url)
    if parsed.scheme.lower() != "file":
        return ""
    raw_path: str = url2pathname(unquote(parsed.path))
    return os.path.normcase(os.path.realpath(raw_path))


def _accumulate_v8_entry(
    entry_path: Path,
    root_real: str,
    exec_by_file: Dict[str, Set[int]],
    hit_by_file: Dict[str, Set[int]],
) -> None:
    """Agrège les résultats V8 d'un fichier JSON de couverture Node.js."""
    try:
        data = json.loads(entry_path.read_text(encoding="utf-8"))
    except Exception:
        return
    for script in data.get("result", []):
        local_p: str = _file_url_to_local_path(str(script.get("url", "")))
        if (
            not local_p
            or not local_p.startswith(root_real + os.sep)
            or f"{os.sep}tests{os.sep}" in local_p
            or f"{os.sep}node_modules{os.sep}" in local_p
            or not os.path.isfile(local_p)
        ):
            continue
        text: str = Path(local_p).read_text(encoding="utf-8", errors="replace")
        starts, code_lines = _collect_js_code_lines(text)
        missed = _extract_missed_lines(script, starts, code_lines, len(text))
        exec_by_file.setdefault(local_p, set()).update(code_lines)
        hit_by_file.setdefault(local_p, set()).update(code_lines - missed)


def parse_v8_coverage_dir(
    cov_dir: str, project_root: str
) -> Tuple[List[str], int, int]:
    """Agrège les JSON V8 et retourne (lignes, total_exec, total_hit)."""
    root_real: str = os.path.normcase(os.path.realpath(project_root))
    hit_by_file: Dict[str, Set[int]] = {}
    exec_by_file: Dict[str, Set[int]] = {}
    if not os.path.isdir(cov_dir):
        return [], 0, 0
    for entry in sorted(os.listdir(cov_dir)):
        if entry.endswith(".json"):
            _accumulate_v8_entry(
                Path(cov_dir, entry), root_real, exec_by_file, hit_by_file
            )
    rows: List[str] = []
    tot_exec: int = 0
    tot_hit: int = 0
    for norm_p, all_set in sorted(exec_by_file.items()):
        hit_set: Set[int] = hit_by_file.get(norm_p, set())
        tot_exec += len(all_set)
        tot_hit += len(hit_set)
        rel_p: str = os.path.relpath(norm_p, project_root).replace("\\", "/")
        pct: float = (100.0 * len(hit_set) / len(all_set)) if all_set else 100.0
        miss_str: str = format_line_ranges(sorted(all_set - hit_set)) or "-"
        rows.append(
            f"{rel_p} | {len(all_set)} | {len(hit_set)} | {pct:.1f}% | {miss_str}"
        )
    return rows, tot_exec, tot_hit
