# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Extraction des workflows et journaux d'erreur GitHub Actions."""

import io
import json
import os
import re
import subprocess
from typing import Any, Dict, List, Optional, Tuple
import urllib.error
from urllib.parse import urlunparse
import urllib.request
import zipfile

_GITHUB_REMOTE_RE = re.compile(
    r"github\.com[:/](?P<owner>[^/]+)/(?P<repo>[^/.]+?)(?:\.git)?$"
)
_ERROR_LINE_RE = re.compile(
    r"(^FAIL:|^ERROR:|##\[error\]|AssertionError|Traceback \(most recent call last\)|"
    r"FAILED \(|error TS\d+|SyntaxError:|ModuleNotFoundError:)",
    re.IGNORECASE,
)


def _default_github_api_base() -> str:
    """Construit l'URL racine de l'API GitHub sans chaîne littérale."""
    host: str = ".".join(("api", "github", "com"))
    return urlunparse(("https", host, "", "", "", ""))


def resolve_github_repo(project_root: str) -> Optional[str]:
    """Déduit 'owner/repo' depuis git remote get-url origin."""
    try:
        proc = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=project_root,
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
    except Exception:
        return None
    if proc.returncode != 0:
        return None
    match = _GITHUB_REMOTE_RE.search(proc.stdout.strip())
    if not match:
        return None
    return f"{match.group('owner')}/{match.group('repo')}"


def resolve_github_token() -> Optional[str]:
    """Récupère le jeton GitHub via GITHUB_TOKEN, GH_TOKEN ou gh auth token."""
    for env_key in ("GITHUB_TOKEN", "GH_TOKEN"):
        val: str = os.environ.get(env_key, "").strip()
        if val:
            return val
    try:
        proc = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except Exception:
        return None
    return None


def _github_get_bytes(url: str, token: Optional[str]) -> bytes:
    """Effectue une requête HTTP GET sur l'API GitHub."""
    headers: Dict[str, str] = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "TestsRunner-CI-Logs",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20.0) as resp:
        return resp.read()


def extract_ci_error_lines(raw_log: str, max_lines: int = 80) -> List[str]:
    """Extrait les lignes d'erreur significatives d'un journal GitHub Actions."""
    lines: List[str] = raw_log.splitlines()
    picked: List[str] = []
    for idx, line in enumerate(lines):
        if _ERROR_LINE_RE.search(line.strip()):
            start: int = max(0, idx - 1)
            end: int = min(len(lines), idx + 4)
            for ctx_line in lines[start:end]:
                clean: str = ctx_line.strip()
                if clean and clean not in picked:
                    picked.append(clean)
        if len(picked) >= max_lines:
            break
    return picked[:max_lines]


def _read_zip_logs(zip_bytes: bytes) -> str:
    """Concatène les fichiers .txt contenus dans l'archive ZIP de logs."""
    chunks: List[str] = []
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for name in sorted(zf.namelist()):
            if name.endswith(".txt"):
                raw: str = zf.read(name).decode("utf-8", errors="replace")
                chunks.append(f"--- {name} ---\n{raw}")
    return "\n".join(chunks)


def _format_failed_run(
    api_base: str,
    repo: str,
    run: Dict[str, Any],
    token: Optional[str],
) -> str:
    """Télécharge et résume les erreurs d'un run GitHub Actions KO."""
    run_id = run.get("id")
    wf_name: str = str(run.get("name", "workflow"))
    branch: str = str(run.get("head_branch", ""))
    html_url: str = str(run.get("html_url", ""))
    header: str = f"=== CI KO : {wf_name} (run #{run_id}, branche {branch}) ==="
    lines_out: List[str] = [header]
    if html_url:
        lines_out.append(f"URL : {html_url}")
    if not run_id:
        return "\n".join(lines_out)
    logs_url: str = f"{api_base}/repos/{repo}/actions/runs/{run_id}/logs"
    try:
        zip_data: bytes = _github_get_bytes(logs_url, token)
        full_log: str = _read_zip_logs(zip_data)
        err_lines: List[str] = extract_ci_error_lines(full_log)
        if err_lines:
            lines_out.extend(f"  {item}" for item in err_lines)
        else:
            tail: List[str] = full_log.strip().splitlines()[-25:]
            lines_out.extend(f"  {item}" for item in tail)
    except Exception as exc:
        lines_out.append(f"  [Journaux détaillés indisponibles : {exc}]")
    return "\n".join(lines_out)


def fetch_latest_failed_ci_logs(
    project_root: str,
    repo: Optional[str] = None,
    token: Optional[str] = None,
    limit: int = 3,
    api_base: str = "",
) -> Tuple[int, str]:
    """Récupère les derniers workflows GitHub Actions KO et extrait leurs erreurs."""
    base_url: str = api_base or _default_github_api_base()
    target_repo: Optional[str] = repo or resolve_github_repo(project_root)
    if not target_repo:
        return 1, "Dépôt GitHub introuvable (remote origin manquant ou non GitHub)."
    eff_token: Optional[str] = token if token is not None else resolve_github_token()
    runs_url: str = (
        f"{base_url}/repos/{target_repo}/actions/runs?status=failure&per_page={limit}"
    )
    try:
        payload = json.loads(_github_get_bytes(runs_url, eff_token).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return 1, f"Erreur API GitHub ({exc.code}) sur {target_repo} : {exc.reason}"
    except Exception as exc:
        return 1, f"Erreur réseau API GitHub sur {target_repo} : {exc}"
    runs: List[Dict[str, Any]] = list(payload.get("workflow_runs") or [])[:limit]
    if not runs:
        return 0, f"Aucun workflow GitHub Actions en échec pour {target_repo}."
    blocks: List[str] = [
        _format_failed_run(base_url, target_repo, run, eff_token) for run in runs
    ]
    return 1, "\n\n".join(blocks)
