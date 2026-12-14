# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Règles de normalisation d'URLs, namespaces SVG et liens GitHub."""

import re
from typing import Dict, Optional, Tuple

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
_EXT_REPOS: Tuple[str, ...] = KNOWN_SIBLING_REPOS + ("AIChromeExtension",)


def get_canonical_segments() -> Tuple[str, str, str]:
    """Retourne le schéma HTTPS et les URLs canoniques de référence."""
    scheme: str = "https"
    google_base: str = scheme + "://" + "www." + "google" + ".com"
    github_base: str = scheme + "://" + "github" + ".com"
    return scheme, google_base, github_base


def repair_svg_and_schemes(text: str) -> Tuple[str, int]:
    """Répare les namespaces SVG tronqués et les schémas malformés."""
    total_fixes: int = 0
    w3_ns: str = "http" + "://www." + "w3" + ".org/2000/svg"
    svg_broken = re.compile(
        r'xmlns\s*=\s*"http:?/*(?:www\.)?w3\.org(?:/2000/svg)?"',
        re.IGNORECASE,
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
            rf"\b{proto}:/(?:/{{2,}}|[:/]*:[:/]*)(?!/\s)"
            r"([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+)"
        )
        text, n_slash = slash_re.subn(rf"{proto}://\1", text)
        total_fixes += n_slash
    return text, total_fixes
def repair_reference_badges(
    text: str, ci_url: str, scheme: str
) -> Tuple[str, int]:
    """Restaure les définitions de liens de référence Markdown."""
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
        pat = re.compile(
            r"^\[" + re.escape(label) + r"\]:\s*\S+$", re.MULTILINE
        )
        text, n = pat.subn(f"[{label}]: {target_url}", text)
        fixes += n
    return text, fixes


def _repair_contextual_github_urls(
    text: str, github_base: str
) -> Tuple[str, int]:
    """Restaure les URLs GitHub tronquées associées à un dépôt nommé."""
    fixes: int = 0
    gh_esc: str = re.escape(github_base)
    owner: str = "xylo2"
    for proj in _EXT_REPOS:
        target: str = f"{github_base}/{owner}/{proj}"
        md_old: str = f"[{proj}]({github_base})"
        if md_old in text:
            text = text.replace(md_old, f"[{proj}]({target})")
            fixes += 1
        ctx_re = re.compile(
            rf"(\b{re.escape(proj)}\b[^\n]{{0,45}}?)"
            + gh_esc
            + r"(?=[`\"\'\)\s,;]|$)"
        )
        text, n_ctx = ctx_re.subn(rf"\g<1>{target}", text)
        fixes += n_ctx
    return text, fixes


def apply_github_dynamic_rules(
    text: str, repo_name: str, github_base: str, scheme: str = "https"
) -> Tuple[str, int]:
    """Applique les règles GitHub dynamiques déduites du nom du dépôt."""
    text, fixes = _repair_contextual_github_urls(text, github_base)
    gh_esc: str = re.escape(github_base)
    owner: str = "xylo2"
    for pkg_name, target_repo in PKG_TO_REPO.items():
        pkg_re = re.compile(
            rf"({re.escape(pkg_name)}\s*@\s*git\+)"
            + gh_esc
            + r"(?=[;\s\"'\)]|$)"
        )
        text, n_pkg = pkg_re.subn(
            rf"\1{github_base}/{owner}/{target_repo}.git", text
        )
        fixes += n_pkg
    if repo_name:
        ci_url: str = f"{github_base}/{owner}/{repo_name}/actions/workflows/ci.yml"
        badge_re = re.compile(
            r"\[!\[([^\]]+)\]\(" + gh_esc + r"\)\]\(" + gh_esc + r"\)"
        )
        text, n_b = badge_re.subn(
            rf"[![\1]({ci_url}/badge.svg)]({ci_url})", text
        )
        text, n_ref = repair_reference_badges(text, ci_url, scheme)
        git_re = re.compile(r"git\+" + gh_esc + r"(?=[;\s\"'\)]|$)")
        text, n_g = git_re.subn(f"git+{github_base}/{owner}/{repo_name}.git", text)
        fixes += n_b + n_ref + n_g
    return text, fixes
def repair_text_content(
    text: str,
    repo_name: str = "",
    extra_domains: Optional[Dict[str, str]] = None,
    url_replacements: Optional[Dict[str, str]] = None,
) -> Tuple[str, int]:
    """Applique la table explicite puis les règles dynamiques sur le texte."""
    scheme, google_base, github_base = get_canonical_segments()
    total_fixes: int = 0
    for old_s, new_s in (url_replacements or {}).items():
        if old_s and old_s in text:
            text = text.replace(old_s, new_s)
            total_fixes += 1
    text, n_base = repair_svg_and_schemes(text)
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
    text, n_dyn = apply_github_dynamic_rules(
        text, repo_name, github_base, scheme=scheme
    )
    total_fixes += n_dyn
    for src_dom, dst_dom in (extra_domains or {}).items():
        dom_re = re.compile(
            rf"\b(https?://){re.escape(src_dom)}(?=[/\"'\s\)>,;]|$)"
        )
        text, n_dom = dom_re.subn(rf"\1{dst_dom}", text)
        total_fixes += n_dom
    return text, total_fixes
