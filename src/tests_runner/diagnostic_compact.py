# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Compactage des diagnostics qualité et export <stem>.summary.log."""

import os
from pathlib import Path
import re
from typing import Callable, Dict, List, Optional, Tuple

_ISSUE_RE = re.compile(
    r"^(?P<head>[^:(]+?)(?:::(?P<sym>[^\s(]+))?\s*"
    r"(?:\(ligne\s+(?P<ln>\d+)\))?:\s*(?P<msg>.+)$"
)


def _normalize_reason(msg: str) -> str:
    """Unifie les variantes numériques (caractères) d'un motif qualité."""
    return re.sub(r"\(\d+\s+car\.\)", "(> max car.)", msg.strip())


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


def build_ai_log_path(console_log_path: str) -> Path:
    """Retourne <stem>.summary.log à côté du fichier console_log_path."""
    src = Path(console_log_path)
    return src.with_name(f"{src.stem}.summary.log")


def write_ai_log(
    console_log_path: str, summary: str, blocks: List[str]
) -> Path:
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
) -> None:
    """Ajoute les sections qualité et taille regroupées aux blocs."""
    if audit_errors:
        err_lines = [f"  - {item}" for item in group_quality_lines(audit_errors)]
        blocks.append("=== ERREURS QUALITÉ CODE ===\n" + "\n".join(err_lines))
    if audit_warnings:
        warn_lines = [
            f"  - {item}" for item in group_quality_lines(audit_warnings)
        ]
        hdr_w = "=== AVERTISSEMENTS TAILLE ===\n"
        blocks.append(hdr_w + "\n".join(warn_lines))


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
) -> int:
    """Imprime, journalise et copie le bilan final du lanceur."""
    if fail_summary:
        print(fail_summary, flush=True)
    has_errors = total_failed > 0 or bool(audit_errors)
    cnt = len(repaired_files)
    fix_note = f" ({cnt} fichier(s) URL/SVG réparé(s))" if cnt else ""
    if has_errors:
        summary = (
            f"ÉCHEC ({total_failed}/{total_tests} tests KO, "
            f"{len(audit_errors)} erreurs qualité){fix_note}\n\n"
        )
        report = truncate_fn(summary + "\n\n".join(blocks))
    else:
        summary = (
            f"SUCCÈS : {total_tests} test(s) exécuté(s), "
            f"0 erreur qualité{fix_note}."
        )
        report = summary
    if console_log_file:
        write_ai_log(console_log_file, summary, blocks)
    print(report, flush=True)
    if report_file:
        Path(report_file).write_text(report, encoding="utf-8", newline="\n")
    if use_clipboard and has_errors:
        clipboard_fn(report)
    return 1 if has_errors else 0


def resolve_caller_log_path(raw_path: Optional[str]) -> Optional[str]:
    """Résout un chemin de log relatif depuis le dossier appelant."""
    if not raw_path:
        return None
    return os.path.abspath(os.path.join(os.getcwd(), raw_path))
