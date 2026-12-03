# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Réparation des URLs et SVG altérés par les interfaces web IA et purge temporaire."""

import os
from pathlib import Path
import re
from typing import Dict, Iterable, Optional, Set, Tuple

EXCLUDED_DIRS: Set[str] = {
    ".venv", "venv", "env", "__pycache__", ".git", ".idea", ".vscode",
    "build", "dist", "node_modules", ".watch_clipboard", ".native_host",
}
TARGET_EXTS: Set[str] = {
    ".py", ".js", ".ts", ".html", ".css", ".svg", ".json", ".md", ".ini", ".toml", ".txt", ".yml", ".yaml",
}
DEFAULT_TEMP_ARTIFACTS: Tuple[str, ...] = ("iaexport", "verification_liens.txt")


def get_canonical_segments() -> Tuple[str, str, str]:
    """Retourne le schéma HTTPS et les URLs canoniques de référence."""
    scheme: str = "https"
    google_base: str = scheme + "://" + "www." + "google" + ".com"
    github_base: str = scheme + "://" + "github" + ".com"
    return scheme, google_base, github_base


def cleanup_temp_files(root_dir: Path, extra_artifacts: Iterable[str] = ()) -> int:
    """Supprime les fichiers temporaires résiduels à la racine du dossier cible."""
    removed: int = 0
    targets: Set[str] = set(DEFAULT_TEMP_ARTIFACTS) | set(extra_artifacts)
    for name in sorted(targets):
        candidate: Path = root_dir / name
        if candidate.is_file():
            candidate.unlink()
            removed += 1
    return removed


def _repair_svg_and_schemes(text: str) -> Tuple[str, int]:
    """Répare les namespaces SVG tronqués et les schémas http(s) malformés."""
    total_fixes: int = 0
    w3_ns: str = "http" + "://www." + "w3" + ".org/2000/svg"
    svg_broken = re.compile(r'xmlns\s*=\s*"http:?/*(?:www\.)?w3\.org(?:/2000/svg)?"', re.IGNORECASE)
    text, n_svg = svg_broken.subn(f'xmlns="{w3_ns}"', text)
    total_fixes += n_svg
    for proto in ("https", "http"):
        dup_proto = re.compile(rf"\b{proto}://{proto}://", re.IGNORECASE)
        text, n_dup = dup_proto.subn(f"{proto}://", text)
        total_fixes += n_dup
        missing_slashes = re.compile(rf"\b{proto}:(?!//)([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+)")
        text, n_miss = missing_slashes.subn(rf"{proto}://\1", text)
        total_fixes += n_miss
        malformed_slashes = re.compile(rf"\b{proto}:/(?:={{0}}|/+)(?!/\s)([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+)")
        text, n_slash = malformed_slashes.subn(rf"{proto}://\1", text)
        total_fixes += n_slash
    return text, total_fixes


def _repair_content(text: str, extra_domains: Optional[Dict[str, str]] = None) -> Tuple[str, int]:
    """Corrige les schémas d'URL altérés, les SVG et normalise les domaines cibles."""
    scheme, google_base, github_base = get_canonical_segments()
    text, total_fixes = _repair_svg_and_schemes(text)
    bare_google = re.compile(re.escape(scheme) + r"://" + r"google\.com(?=[/\"'\s\)>,;]|$)")
    text, n_g = bare_google.subn(google_base, text)
    total_fixes += n_g
    bare_github = re.compile(re.escape(scheme) + r"://www\." + r"github\.com(?=[/\"'\s\)>,;]|$)")
    text, n_gh = bare_github.subn(github_base, text)
    total_fixes += n_gh
    for src_domain, dst_domain in (extra_domains or {}).items():
        dom_re = re.compile(rf"\b(https?://){re.escape(src_domain)}(?=[/\"'\s\)>,;]|$)")
        text, n_dom = dom_re.subn(rf"\1{dst_domain}", text)
        total_fixes += n_dom
    return text, total_fixes


def repair_project_urls(
    root_dir: Path,
    extra_excluded_dirs: Iterable[str] = (),
    extra_artifacts: Iterable[str] = (),
    extra_domains: Optional[Dict[str, str]] = None,
) -> Dict[str, int]:
    """Parcourt l'arborescence et répare les URLs/SVG altérés dans les fichiers texte."""
    cleanup_temp_files(root_dir, extra_artifacts=extra_artifacts)
    excluded: Set[str] = EXCLUDED_DIRS | set(extra_excluded_dirs)
    results: Dict[str, int] = {}
    for curr_root, dirs, files in os.walk(root_dir):
        dirs[:] = sorted(d for d in dirs if d not in excluded)
        curr_path: Path = Path(curr_root)
        for fname in sorted(files):
            fpath: Path = curr_path / fname
            if fpath.suffix.lower() not in TARGET_EXTS:
                continue
            try:
                original: str = fpath.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            repaired, count = _repair_content(original, extra_domains=extra_domains)
            rel_key: str = fpath.relative_to(root_dir).as_posix()
            modified: int = 1 if (count > 0 and repaired != original) else 0
            results[rel_key] = modified
            if modified:
                fpath.write_text(repaired, encoding="utf-8", newline="\n")
    return results
