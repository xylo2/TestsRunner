# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Formatage unifié et coloré des sorties de tests (Python & Node)."""

import os
import sys
from typing import List

_GREEN: str = "\x1b[32m"
_RED: str = "\x1b[31m"
_YELLOW: str = "\x1b[33m"
_CYAN: str = "\x1b[36m"
_RESET: str = "\x1b[0m"


def should_use_color() -> bool:
    """Active ANSI sur TTY ou FORCE_COLOR=1 (sauf si NO_COLOR est défini)."""
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR") == "1":
        return True
    return bool(getattr(sys.stdout, "isatty", lambda: False)())


def _paint(text: str, color: str) -> str:
    """Entoure text d'un code ANSI si la coloration est active."""
    if not should_use_color():
        return text
    return f"{color}{text}{_RESET}"


def format_group_header(group_name: str, count_label: str = "") -> str:
    """Formate l'en-tête d'un groupe ou fichier de tests."""
    suffix: str = f" ({count_label})" if count_label else ""
    return _paint(f"\n▸ {group_name}{suffix}", _CYAN)


def format_test_event(
    idx: int, total: int, name: str, status: str, detail: str = ""
) -> str:
    """Formate une ligne de test [idx/total] avec picto et couleur."""
    counter: str = f"[{idx}/{total}]" if total > 0 else f"[{idx}]"
    if status == "ok":
        badge: str = _paint("✔", _GREEN)
    elif status == "skip":
        badge = _paint("⚠", _YELLOW)
    else:
        badge = _paint("✖", _RED)
    extra: str = f" ({detail})" if detail else ""
    return f"  {badge} {counter} {name}{extra}"


def format_failure_summary(failed_items: List[str]) -> str:
    """Formate la liste finale unifiée des tests en échec."""
    if not failed_items:
        return ""
    header: str = _paint(
        f"\n=== RÉCAPITULATIF DES ÉCHECS ({len(failed_items)}) ===", _RED
    )
    lines: List[str] = [header]
    for item in failed_items:
        lines.append(f"  {_paint('✖', _RED)} {item}")
    return "\n".join(lines)
