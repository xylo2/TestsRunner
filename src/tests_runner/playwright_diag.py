# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Collecte et formatage des diagnostics E2E Playwright (JS, DOM, trace)."""

import traceback
from typing import Any, List, Optional

E2E_DIAG_MARKER: str = "=== DIAGNOSTIC E2E DÉTAILLÉ ==="


def attach_page_diagnostics(
    page: Any,
    logs: List[str],
    live: bool = True,
    timeout_ms: int = 10000,
) -> None:
    """Enregistre les erreurs JS (pageerror, console.error) d'une page."""
    if hasattr(page, "set_default_timeout"):
        page.set_default_timeout(timeout_ms)

    def _on_err(err: Any) -> None:
        """Capture une exception JavaScript non interceptée."""
        line: str = f"[pageerror] {err}"
        logs.append(line)
        if live:
            print(f"[E2E][JS] {line}", flush=True)

    def _on_msg(msg: Any) -> None:
        """Capture un message console du navigateur."""
        msg_type: str = str(getattr(msg, "type", "log"))
        if not live and msg_type not in ("error", "warning"):
            return
        line: str = f"[console.{msg_type}] {getattr(msg, 'text', '')}"
        logs.append(line)
        if live:
            print(f"[E2E][JS] {line}", flush=True)

    page.on("pageerror", _on_err)
    page.on("console", _on_msg)


def collect_page_dom_state(
    page: Any,
    init_expr: str = "true",
    max_dom_chars: int = 800,
) -> str:
    """Extrait l'URL courante, l'état d'initialisation et un extrait DOM."""
    if page is None:
        return "page non ouverte"
    try:
        js: str = (
            f"() => ({{url: location.href, init: Boolean({init_expr}),"
            f" body: (document.body?.innerHTML || '').slice(0, {int(max_dom_chars)})}})"
        )
        info: dict[str, Any] = page.evaluate(js)
        url_val: Any = info.get("url", "")
        init_val: Any = info.get("init", False)
        return f"URL={url_val} | init={init_val}\nDOM={info.get('body', '')}"
    except Exception as err:
        return f"État DOM indisponible : {err}"


def format_playwright_failure(
    exc: BaseException,
    logs: Optional[List[str]] = None,
    page: Any = None,
    init_expr: str = "true",
) -> str:
    """Assemble la stacktrace complète, les erreurs JS et l'extrait DOM."""
    tb: str = "".join(
        traceback.format_exception(type(exc), exc, exc.__traceback__)
    ).strip()
    entries: List[str] = list(logs or [])
    js_errors: List[str] = [
        ln for ln in entries if ln.startswith(("[pageerror]", "[console.error]"))
    ]
    js_block: str = "\n".join(js_errors[-15:] or entries[-15:]) or "aucun log console"
    dom_block: str = collect_page_dom_state(page, init_expr=init_expr)
    return (
        f"{E2E_DIAG_MARKER}\n"
        f"[Stacktrace]\n{tb}\n\n"
        f"[Erreurs JS / Console]\n{js_block}\n\n"
        f"[Extrait DOM]\n{dom_block}"
    )


def ensure_e2e_diagnostic(exc: BaseException) -> str:
    """Garantit un bloc de diagnostic structuré pour toute exception E2E."""
    detail: str = str(exc).strip()
    if E2E_DIAG_MARKER in detail:
        return detail
    tb: str = "".join(
        traceback.format_exception(type(exc), exc, exc.__traceback__)
    ).strip()
    return f"{E2E_DIAG_MARKER}\n[Stacktrace]\n{tb}"
