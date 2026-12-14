# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Réparation des URLs/SVG altérés et purge des artefacts temporaires."""

import os
from pathlib import Path
import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

from tests_runner.url_rules import (
    KNOWN_SIBLING_REPOS,
    PKG_TO_REPO,
    get_canonical_segments,
    repair_text_content,
)

__all__ = [
    "DEFAULT_TEMP_ARTIFACTS",
    "EXCLUDED_DIRS",
    "KNOWN_SIBLING_REPOS",
    "PKG_TO_REPO",
    "TARGET_EXTS",
    "cleanup_temp_files",
    "get_canonical_segments",
    "repair_project_urls",
]

EXCLUDED_DIRS: Set[str] = {
    ".venv", "venv", "env", "__pycache__", ".git", ".idea", ".vscode",
    "build", "dist", "node_modules", ".watch_clipboard", ".native_host",
}
TARGET_EXTS: Set[str] = {
    ".py", ".js", ".ts", ".html", ".css", ".svg",
    ".json", ".md", ".ini", ".toml", ".txt", ".yml", ".yaml",
}
DEFAULT_TEMP_ARTIFACTS: Tuple[str, ...] = ("iaexport", "verification_liens.txt")

def _repair_chrome_manifest_wildcards(raw_text: str) -> str:
    """Restaure les motifs wildcard Chrome MV3 altérés."""
    if '"manifest_version"' not in raw_text or '"content_scripts"' not in raw_text:
        return raw_text
    scheme: str = "*://"
    g_com: str = ".".join(("google", "com"))
    g_fr: str = ".".join(("google", "fr"))
    ds_root: str = ".".join(("deepseek", "com"))
    patterns: List[str] = [
        f'"{scheme}*.{g_com}/*"',
        f'"{scheme}*.{g_fr}/*"',
        f'"{scheme}{ds_root}/*"',
        f'"{scheme}*.{ds_root}/*"',
    ]
    joined: str = ", ".join(patterns)
    matches_str: str = f'"matches": [{joined}]'
    repaired: str = re.sub(
        r'"matches"\s*:\s*\[[^\]]*\]',
        matches_str,
        raw_text,
    )
    proto_sep: str = "".join(("https", ":", "//"))
    return repaired.replace(scheme + proto_sep, scheme)

def cleanup_temp_files(
    root_dir: Path,
    extra_artifacts: Iterable[str] = (),
    check_only: bool = False,
    found_artifacts: Optional[List[str]] = None,
) -> int:
    """Supprime (ou recense) les temporaires racine et .tmp_shared_*."""
    removed: int = 0
    targets: Set[str] = set(DEFAULT_TEMP_ARTIFACTS) | set(extra_artifacts)
    for name in sorted(targets):
        candidate: Path = root_dir / name
        if candidate.is_file():
            if found_artifacts is not None:
                found_artifacts.append(name)
            if not check_only:
                candidate.unlink()
            removed += 1
    for curr_root, dirs, files in os.walk(root_dir):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS)
        for fname in sorted(files):
            if fname.startswith(".tmp_shared_"):
                fpath: Path = Path(curr_root, fname)
                if found_artifacts is not None:
                    found_artifacts.append(fpath.relative_to(root_dir).as_posix())
                if not check_only:
                    fpath.unlink(missing_ok=True)
                removed += 1
    return removed

def _process_single_url_file(
    fpath: Path,
    eff_repo: str,
    extra_domains: Optional[Dict[str, str]],
    url_replacements: Optional[Dict[str, str]],
    check_only: bool,
) -> Optional[int]:
    """Analyse et répare (si non check_only) un fichier éligible."""
    try:
        original: str = fpath.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None
    if fpath.name.lower() == "manifest.json":
        repaired: str = _repair_chrome_manifest_wildcards(original)
        modified: int = 1 if repaired != original else 0
    else:
        repaired, count = repair_text_content(
            original, eff_repo, extra_domains, url_replacements
        )
        modified = 1 if (count > 0 and repaired != original) else 0
    if modified and not check_only:
        fpath.write_text(repaired, encoding="utf-8", newline="\n")
    return modified

def repair_project_urls(
    root_dir: Path,
    extra_excluded_dirs: Iterable[str] = (),
    extra_artifacts: Iterable[str] = (),
    extra_domains: Optional[Dict[str, str]] = None,
    url_replacements: Optional[Dict[str, str]] = None,
    repo_name: str = "",
    check_only: bool = False,
    found_artifacts: Optional[List[str]] = None,
) -> Dict[str, int]:
    """Parcourt l'arborescence et répare (ou contrôle) les URLs/SVG altérés."""
    cleanup_temp_files(
        root_dir,
        extra_artifacts,
        check_only=check_only,
        found_artifacts=found_artifacts,
    )
    excluded: Set[str] = EXCLUDED_DIRS | set(extra_excluded_dirs)
    eff_repo: str = repo_name.strip() or root_dir.resolve().name
    results: Dict[str, int] = {}
    for curr_root, dirs, files in os.walk(root_dir):
        dirs[:] = sorted(d for d in dirs if d not in excluded)
        curr_path: Path = Path(curr_root)
        for fname in sorted(files):
            fpath: Path = curr_path / fname
            if fpath.suffix.lower() not in TARGET_EXTS:
                continue
            status = _process_single_url_file(
                fpath, eff_repo, extra_domains, url_replacements, check_only
            )
            if status is not None:
                results[fpath.relative_to(root_dir).as_posix()] = status
    return results
