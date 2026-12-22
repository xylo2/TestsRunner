# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Compactage des diagnostics qualité et export <stem>.summary.log."""

import os
from pathlib import Path
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

_ISSUE_RE = re.compile(
    r"^(?P<head>[^:(]+?)(?:::(?P<sym>[^\s(]+))?\s*"
    r"(?:\(ligne\s+(?P<ln>\d+)\))?:\s*(?P<msg>.+)$"
)
_SIZE_WARN_PREFIX: str = "=== AVERTISSEMENTS TAILLE ==="
_FILE_COUNT_HINT: str = "vérifie ta méthode de comptage : sauts de ligne / outil Python"
_COUNT_RE = re.compile(r"^(?P<cnt>\d+)\s+lignes\b")


def _normalize_reason(msg: str) -> str:
    """Unifie les variantes numériques (caractères) d'un motif qualité."""
    return re.sub(r"\(\d+\s+car\.\)", "(> max car.)", msg.strip())


def format_stage_line(label: str, status: str, detail: str = "") -> str:
    """Formate une ligne d'état (ok, non exécutés ou ko avec détail)."""
    clean_detail: str = detail.strip()
    if status == "ko" and clean_detail:
        indented: str = "\n".join(f"  {ln}" for ln in clean_detail.splitlines())
        return f"{label} : ko\n{indented}"
    return f"{label} : {status}"


def _split_size_items(
    items: List[str],
) -> Tuple[List[str], List[str], List[str]]:
    """Classe items en (fonctions, fichiers, autres) pour la taille."""
    func_items: List[str] = []
    file_items: List[str] = []
    other_items: List[str] = []
    for raw in items:
        clean: str = raw.strip()
        match = _ISSUE_RE.match(clean)
        if not match:
            other_items.append(clean)
            continue
        head: str = match.group("head").strip()
        sym: str = match.group("sym") or ""
        cnt_match = _COUNT_RE.match(match.group("msg").strip())
        if not cnt_match:
            other_items.append(clean)
            continue
        label: str = f"{cnt_match.group('cnt')} lignes"
        if sym:
            func_items.append(f"{head}::{sym} ({label})")
        else:
            file_items.append(f"{head} ({label})")
    return func_items, file_items, other_items


def _render_size_sections(
    func_items: List[str],
    file_items: List[str],
    indent: str = "  - ",
    is_warning: bool = False,
    config: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """Formate les sous-blocs de taille selon les seuils configurés."""
    cfg: Dict[str, Any] = config or {}
    warn_fn: int = int(cfg.get("warn_function_lines", 35))
    max_fn: int = int(cfg.get("max_function_lines", 50))
    warn_fl: int = int(cfg.get("warn_file_lines", 210))
    max_fl: int = int(cfg.get("max_file_lines", 250))
    parts: List[str] = []
    if is_warning:
        fn_hdr = f"Fonctions à surveiller (warning > {warn_fn} lignes, max {max_fn}) :"
        file_hdr = (
            f"Fichiers à surveiller (warning >= {warn_fl} lignes, max {max_fl}) :"
        )
    else:
        fn_hdr = f"Fonctions trop longues (erreur > {max_fn} lignes) :"
        file_hdr = (
            f"Fichiers trop longs (erreur > {max_fl} lignes — {_FILE_COUNT_HINT}) :"
        )
    if func_items:
        lines_fn = [f"{indent}{item}" for item in func_items]
        parts.append(fn_hdr + "\n" + "\n".join(lines_fn))
    if file_items:
        lines_f = [f"{indent}{item}" for item in file_items]
        parts.append(file_hdr + "\n" + "\n".join(lines_f))
    return parts


def group_quality_lines(items: List[str]) -> List[str]:
    """Regroupe les anomalies par (fichier, motif) avec lignes triées."""
    grouped: Dict[Tuple[str, str], List[str]] = {}
    passthrough: List[str] = []
    for raw in items:
        match = _ISSUE_RE.match(raw.strip())
        if not match:
            passthrough.append(raw.strip())
            continue
        head: str = match.group("head").strip()
        sym: str = match.group("sym") or ""
        ln: str = match.group("ln") or ""
        reason: str = _normalize_reason(match.group("msg"))
        ref: str = f"{sym}:{ln}" if (sym and ln) else (sym or ln)
        bucket = grouped.setdefault((head, reason), [])
        if ref:
            bucket.append(ref)
    lines: List[str] = []
    for (head, reason), refs in grouped.items():
        if refs:
            preview: str = ", ".join(refs[:12])
            suffix: str = f", +{len(refs) - 12}" if len(refs) > 12 else ""
            lines.append(f"{head}: {reason} ({len(refs)}) [{preview}{suffix}]")
        else:
            lines.append(f"{head}: {reason}")
    lines.extend(passthrough)
    return lines


def _format_size_warning_block(
    audit_warnings: List[str], config: Optional[Dict[str, Any]] = None
) -> str:
    """Sépare les avertissements de taille en fonctions et fichiers."""
    func_items, file_items, other_items = _split_size_items(audit_warnings)
    sections: List[str] = [_SIZE_WARN_PREFIX]
    sections.extend(
        _render_size_sections(func_items, file_items, is_warning=True, config=config)
    )
    for item in other_items:
        sections.append(f"  - {item}")
    return "\n\n".join(sections)


def build_ai_log_path(console_log_path: str) -> Path:
    """Retourne <stem>.summary.log à côté du fichier console_log_path."""
    src = Path(console_log_path)
    return src.with_name(f"{src.stem}.summary.log")


def write_ai_log(console_log_path: str, summary: str, blocks: List[str]) -> Path:
    """Écrit le condensé complet sans tronquer les stacktraces KO."""
    target: Path = build_ai_log_path(console_log_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    body: str = "\n\n".join([summary.strip(), *blocks]).strip() + "\n"
    target.write_text(body, encoding="utf-8", newline="\n")
    return target


def append_audit_blocks(
    audit_errors: List[str],
    audit_warnings: List[str],
    blocks: List[str],
    config: Optional[Dict[str, Any]] = None,
) -> None:
    """Ajoute les sections qualité et taille regroupées aux blocs."""
    if audit_errors:
        fn_errs, file_errs, other_errs = _split_size_items(audit_errors)
        parts: List[str] = []
        if other_errs:
            grouped = [f"  - {it}" for it in group_quality_lines(other_errs)]
            parts.append("\n".join(grouped))
        parts.extend(_render_size_sections(fn_errs, file_errs, config=config))
        blocks.append("=== ERREURS QUALITÉ CODE ===\n" + "\n\n".join(parts))
    if audit_warnings:
        blocks.append(_format_size_warning_block(audit_warnings, config=config))


def resolve_caller_log_path(raw_path: Optional[str]) -> Optional[str]:
    """Résout un chemin de log relatif depuis le dossier appelant."""
    if not raw_path:
        return None
    return os.path.abspath(os.path.join(os.getcwd(), raw_path))


def _build_report_payload(
    total_tests: int,
    total_failed: int,
    audit_errors: List[str],
    repaired_files: List[str],
    blocks: List[str],
    truncate_fn: Callable[[str], str],
    stage_lines: Optional[List[str]],
) -> Tuple[bool, str, List[str], str]:
    """Assemble le résumé, les blocs visibles et le texte final."""
    has_errors = total_failed > 0 or bool(audit_errors)
    cnt = len(repaired_files)
    fix_note = f" ({cnt} fichier(s) URL/SVG réparé(s))" if cnt else ""
    stage_block: List[str] = ["\n".join(stage_lines)] if stage_lines else []
    if has_errors:
        kept = [b for b in blocks if not b.startswith(_SIZE_WARN_PREFIX)]
        summary = (
            f"ÉCHEC ({total_failed}/{total_tests} tests KO, "
            f"{len(audit_errors)} erreurs qualité){fix_note}"
        )
        visible = [*stage_block, *kept]
        joined = "\n\n".join([summary, *visible])
        return True, summary, visible, truncate_fn(joined)
    kept = [b for b in blocks if b.startswith(_SIZE_WARN_PREFIX)]
    summary = f"SUCCÈS : {total_tests} test(s) exécuté(s), 0 erreur qualité{fix_note}."
    visible = [*stage_block, *kept]
    return False, summary, visible, "\n\n".join([summary, *visible])


def emit_runner_report(
    total_tests: int,
    total_failed: int,
    audit_errors: List[str],
    repaired_files: List[str],
    blocks: List[str],
    fail_summary: str,
    console_log_file: Optional[str],
    report_file: Optional[str],
    use_clipboard: bool,
    clipboard_fn: Callable[[str], None],
    truncate_fn: Callable[[str], str],
    stage_lines: Optional[List[str]] = None,
) -> int:
    """Imprime, journalise et copie le bilan final du lanceur."""
    if fail_summary:
        print(fail_summary, flush=True)
    has_errors, summary, visible_blocks, report = _build_report_payload(
        total_tests,
        total_failed,
        audit_errors,
        repaired_files,
        blocks,
        truncate_fn,
        stage_lines,
    )
    if console_log_file:
        write_ai_log(console_log_file, summary, visible_blocks)
    print(report, flush=True)
    if report_file:
        Path(report_file).write_text(report, encoding="utf-8", newline="\n")
    if use_clipboard and has_errors:
        clipboard_fn(report)
    return 1 if has_errors else 0
