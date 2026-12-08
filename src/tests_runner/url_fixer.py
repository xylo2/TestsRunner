# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Réparation des URLs/SVG altérés (table ou déduction dynamique) et purge."""

import os
from pathlib import Path
import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

EXCLUDED_DIRS: Set[str] = {
    ".venv", "venv", "env", "__pycache__", ".git", ".idea", ".vscode",
    "build", "dist", "node_modules", ".watch_clipboard", ".native_host",
}
TARGET_EXTS: Set[str] = {
    ".py", ".js", ".ts", ".html", ".css", ".svg",
    ".json", ".md", ".ini", ".toml", ".txt", ".yml", ".yaml",
}
DEFAULT_TEMP_ARTIFACTS: Tuple[str, ...] = ("iaexport", "verification_liens.txt")
KNOWN_SIBLING_REPOS: Tuple[str, ...] = (
    "AnonVault", "AudioTranscriber", "ContactsNormalizer",
    "DesktopAppKit", "DocumentExtractor", "MediaReader",
    "ProjectExporter", "TextAnonymizer", "TestsRunner",
)
PKG_TO_REPO: Dict[str, str] = {
    "tests-runner": "TestsRunner",
    "desktop-app-kit": "DesktopAppKit",
    "project-exporter": "ProjectExporter",
    "contact-normalizer": "ContactsNormalizer",
    "text-anonymizer": "TextAnonymizer",
    "audio-transcriber": "AudioTranscriber",
    "document-extractor": "DocumentExtractor",
}


def get_canonical_segments() -> Tuple[str, str, str]:
    """Retourne le schéma HTTPS et les URLs canoniques de référence."""
    scheme: str = "https"
    google_base: str = scheme + "://" + "www." + "google" + ".com"
    github_base: str = scheme + "://" + "github" + ".com"
    return scheme, google_base, github_base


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
def _repair_svg_and_schemes(text: str) -> Tuple[str, int]:
    """Répare les namespaces SVG tronqués et les schémas http(s) malformés."""
    total_fixes: int = 0
    w3_ns: str = "http" + "://www." + "w3" + ".org/2000/svg"
    svg_broken = re.compile(
        r'xmlns\s*=\s*"http:?/*(?:www\.)?w3\.org(?:/2000/svg)?"', re.IGNORECASE
    )
    text, n_svg = svg_broken.subn(f'xmlns="{w3_ns}"', text)
    total_fixes += n_svg
    for proto in ("https", "http"):
        dup_proto = re.compile(rf"\b{proto}://{proto}://", re.IGNORECASE)
        text, n_dup = dup_proto.subn(f"{proto}://", text)
        total_fixes += n_dup
        miss_re = re.compile(
            rf"\b{proto}:(?!//)([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+)"
        )
        text, n_miss = miss_re.subn(rf"{proto}://\1", text)
        total_fixes += n_miss
        slash_re = re.compile(
            rf"\b{proto}:/(?:={{0}}|[:/]+)(?!/\s)"
            r"([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+)"
        )
        text, n_slash = slash_re.subn(rf"{proto}://\1", text)
        total_fixes += n_slash
    return text, total_fixes


def _repair_reference_badges(text: str, ci_url: str, scheme: str) -> Tuple[str, int]:
    """Restaure les définitions de liens de référence Markdown ([ci-badge], etc.)."""
    lic_badge: str = (
        scheme + "://img." + "shields" + ".io/badge/License-GPLv3-blue.svg"
    )
    refs: Tuple[Tuple[str, str], ...] = (
        ("ci-badge", f"{ci_url}/badge.svg"),
        ("ci-url", ci_url),
        ("lic-badge", lic_badge),
    )
    fixes: int = 0
    for label, target_url in refs:
        pat = re.compile(r"^\[" + re.escape(label) + r"\]:\s*\S+$", re.MULTILINE)
        text, n = pat.subn(f"[{label}]: {target_url}", text)
        fixes += n
    return text, fixes


def _apply_github_dynamic_rules(
    text: str, repo_name: str, github_base: str, scheme: str = "https"
) -> Tuple[str, int]:
    """Applique les règles GitHub dynamiques déduites du nom du dépôt."""
    fixes: int = 0
    for proj in KNOWN_SIBLING_REPOS:
        old_lnk: str = f"[{proj}]({github_base})"
        new_lnk: str = f"[{proj}]({github_base}/xylo2/{proj})"
        if old_lnk in text:
            text = text.replace(old_lnk, new_lnk)
            fixes += 1
    for pkg_name, target_repo in PKG_TO_REPO.items():
        pkg_re = re.compile(
            rf"({re.escape(pkg_name)}\s*@\s*git\+)"
            + re.escape(github_base)
            + r"(?=[;\s\"'\)]|$)"
        )
        text, n_pkg = pkg_re.subn(rf"\1{github_base}/xylo2/{target_repo}.git", text)
        fixes += n_pkg
    if repo_name:
        ci_url: str = f"{github_base}/xylo2/{repo_name}/actions/workflows/ci.yml"
        badge_re = re.compile(
            r"\[!\[([^\]]+)\]\(" + re.escape(github_base)
            + r"\)\]\(" + re.escape(github_base) + r"\)"
        )
        text, n_b = badge_re.subn(rf"[![\1]({ci_url}/badge.svg)]({ci_url})", text)
        fixes += n_b
        text, n_ref = _repair_reference_badges(text, ci_url, scheme)
        fixes += n_ref
        git_re = re.compile(r"git\+" + re.escape(github_base) + r"(?=[;\s\"'\)]|$)")
        text, n_g = git_re.subn(f"git+{github_base}/xylo2/{repo_name}.git", text)
        fixes += n_g
    return text, fixes
def _repair_content(
    text: str,
    repo_name: str = "",
    extra_domains: Optional[Dict[str, str]] = None,
    url_replacements: Optional[Dict[str, str]] = None,
) -> Tuple[str, int]:
    """Applique la table explicite puis les règles dynamiques sur le contenu."""
    scheme, google_base, github_base = get_canonical_segments()
    total_fixes: int = 0
    for old_s, new_s in (url_replacements or {}).items():
        if old_s and old_s in text:
            text = text.replace(old_s, new_s)
            total_fixes += 1
    text, n_base = _repair_svg_and_schemes(text)
    total_fixes += n_base
    bare_google = re.compile(
        re.escape(scheme) + r"://" + r"google\.com(?=[/\"'\s\)>,;]|$)"
    )
    text, n_g = bare_google.subn(google_base, text)
    bare_github = re.compile(
        re.escape(scheme) + r"://www\." + r"github\.com(?=[/\"'\s\)>,;]|$)"
    )
    text, n_gh = bare_github.subn(github_base, text)
    total_fixes += n_g + n_gh
    text, n_dyn = _apply_github_dynamic_rules(
        text, repo_name, github_base, scheme=scheme
    )
    total_fixes += n_dyn
    for src_dom, dst_dom in (extra_domains or {}).items():
        dom_re = re.compile(rf"\b(https?://){re.escape(src_dom)}(?=[/\"'\s\)>,;]|$)")
        text, n_dom = dom_re.subn(rf"\1{dst_dom}", text)
        total_fixes += n_dom
    return text, total_fixes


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
    repaired, count = _repair_content(
        original, eff_repo, extra_domains, url_replacements
    )
    modified: int = 1 if (count > 0 and repaired != original) else 0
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
        root_dir, extra_artifacts, check_only=check_only, found_artifacts=found_artifacts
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
