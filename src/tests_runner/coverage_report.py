# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Analyse de couverture par fichier Python via tokenize/AST, coverage.py ou trace."""

import ast
from dataclasses import dataclass
import io
import os
import tokenize
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

SKIP_DIRS: Set[str] = {
    "tests", "__pycache__", ".venv", "venv", ".git",
    ".watch_clipboard", ".native_host", "node_modules", "build", "dist",
}


def format_line_ranges(lines: List[int]) -> str:
    """Formate une liste triée de numéros de lignes en plages compactes."""
    if not lines:
        return ""
    sorted_lines: List[int] = sorted(set(lines))
    ranges: List[str] = []
    start: int = sorted_lines[0]
    prev: int = start
    for num in sorted_lines[1:]:
        if num == prev + 1:
            prev = num
            continue
        ranges.append(f"{start}-{prev}" if start != prev else str(start))
        start = num
        prev = num
    ranges.append(f"{start}-{prev}" if start != prev else str(start))
    return ", ".join(ranges)


@dataclass(frozen=True)
class CoverageRow:
    """Statistiques de couverture d'un fichier source Python."""

    rel_path: str
    executable: int
    covered: int
    missing: List[int]

    @property
    def rate(self) -> float:
        """Pourcentage de lignes exécutables couvertes."""
        if self.executable == 0:
            return 100.0
        return (self.covered / self.executable) * 100.0


def _collect_docstring_lines(source: str) -> Set[int]:
    """Identifie les numéros de lignes appartenant aux docstrings via AST."""
    doc_lines: Set[int] = set()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return doc_lines
    for node in ast.walk(tree):
        if not isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            continue
        if not node.body:
            continue
        first = next(iter(node.body))
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            end_ln: int = getattr(first, "end_lineno", first.lineno)
            doc_lines.update(range(first.lineno, end_ln + 1))
    return doc_lines


def get_executable_lines(filepath: str) -> Set[int]:
    """Retourne les numéros de lignes de début d'instruction exécutable."""
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f_in:
            source: str = f_in.read()
    except OSError:
        return set()
    doc_lines: Set[int] = _collect_docstring_lines(source)
    exec_lines: Set[int] = set()
    ignored_types = {
        tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE,
        tokenize.INDENT, tokenize.DEDENT, tokenize.ENCODING, tokenize.ENDMARKER,
    }
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        at_stmt_start: bool = True
        for tok_type, _, start, _, _ in tokens:
            if tok_type == tokenize.NEWLINE:
                at_stmt_start = True
                continue
            if tok_type in ignored_types or start[0] in doc_lines:
                continue
            if at_stmt_start:
                exec_lines.add(start[0])
                at_stmt_start = False
    except tokenize.TokenError:
        pass
    return exec_lines


class CoverageReporter:
    """Calcule et formate le rapport de couverture des modules d'un répertoire."""

    def __init__(
        self,
        scan_dirs: Iterable[str],
        base_dir: str,
        tracer: Optional[Any] = None,
        cov_data: Optional[Any] = None,
    ) -> None:
        """Initialise le rapporteur avec dossiers cibles, racine et coverage/trace."""
        self.scan_dirs: List[str] = [
            os.path.realpath(d) for d in scan_dirs if os.path.isdir(d)
        ]
        self.base_dir: str = os.path.realpath(base_dir)
        self.tracer: Optional[Any] = tracer
        self.cov_data: Optional[Any] = cov_data

    def _build_executed_map(self) -> Dict[str, Set[int]]:
        """Regroupe les numéros de lignes exécutées par fichier normalisé."""
        executed_by_file: Dict[str, Set[int]] = {}
        if self.cov_data is not None:
            for fname in self.cov_data.measured_files():
                lines = self.cov_data.lines(fname) or []
                if lines:
                    norm_p: str = os.path.normcase(os.path.realpath(fname))
                    executed_by_file.setdefault(norm_p, set()).update(lines)
            return executed_by_file
        if self.tracer is None:
            return executed_by_file
        for (filename, lineno), hit_count in self.tracer.results().counts.items():
            if hit_count > 0:
                norm_path: str = os.path.normcase(os.path.realpath(filename))
                executed_by_file.setdefault(norm_path, set()).add(lineno)
        return executed_by_file

    def collect_rows(self) -> List[CoverageRow]:
        """Collecte les métriques de couverture pour chaque module Python."""
        executed_by_file: Dict[str, Set[int]] = self._build_executed_map()
        rows: List[CoverageRow] = []
        seen: Set[str] = set()
        for root_dir in self.scan_dirs:
            for curr_root, dirs, files in os.walk(root_dir):
                dirs[:] = sorted(
                    d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")
                )
                for fname in sorted(files):
                    if (
                        not fname.endswith(".py")
                        or fname.startswith("test_")
                        or fname == "__init__.py"
                    ):
                        continue
                    full_path: str = os.path.join(curr_root, fname)
                    norm_key: str = os.path.normcase(os.path.realpath(full_path))
                    if norm_key in seen:
                        continue
                    seen.add(norm_key)
                    exec_lines: Set[int] = get_executable_lines(full_path)
                    hit_lines: Set[int] = (
                        executed_by_file.get(norm_key, set()) & exec_lines
                    )
                    rel_path: str = os.path.relpath(
                        full_path, self.base_dir
                    ).replace("\\", "/")
                    missing_lines: List[int] = sorted(exec_lines - hit_lines)
                    rows.append(
                        CoverageRow(
                            rel_path, len(exec_lines), len(hit_lines), missing_lines
                        )
                    )
        return rows

    def compute_global_rate(self, rows: List[CoverageRow]) -> float:
        """Calcule le taux global de couverture sur l'ensemble des lignes."""
        tot_exec: int = sum(r.executable for r in rows)
        tot_cov: int = sum(r.covered for r in rows)
        return (tot_cov / tot_exec * 100.0) if tot_exec > 0 else 100.0

    def format_report_with_rate(self) -> Tuple[str, float]:
        """Génère le tableau récapitulatif texte et retourne le taux global."""
        rows: List[CoverageRow] = self.collect_rows()
        if not rows:
            return "Aucun module source mesurable pour la couverture.", 100.0
        header: str = (
            f"{'Fichier':<45} {'Stmts':>6} {'Miss':>6} {'Couv.':>7}  "
            "Lignes manquantes"
        )
        lines: List[str] = ["=== RAPPORT DE COUVERTURE ===", header, "-" * 85]
        tot_exec: int = sum(r.executable for r in rows)
        tot_cov: int = sum(r.covered for r in rows)
        for row in rows:
            miss_preview: str = format_line_ranges(row.missing)
            miss_cnt: int = row.executable - row.covered
            lines.append(
                f"{row.rel_path:<45} {row.executable:>6} {miss_cnt:>6} "
                f"{row.rate:>6.1f}%  {miss_preview}"
            )
        global_rate: float = self.compute_global_rate(rows)
        tot_miss: int = tot_exec - tot_cov
        lines.extend([
            "-" * 85,
            f"{'TOTAL':<45} {tot_exec:>6} {tot_miss:>6} {global_rate:>6.1f}%",
        ])
        return "\n".join(lines), global_rate

    def format_report(self) -> str:
        """Génère le tableau récapitulatif texte de la couverture."""
        report_text, _ = self.format_report_with_rate()
        return report_text
