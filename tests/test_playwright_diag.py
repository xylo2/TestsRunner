# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires pour playwright_diag et le rapport d'échec E2E."""

from types import SimpleNamespace
import unittest

from tests_runner.e2e_runner import format_e2e_failure_report
from tests_runner.playwright_diag import (
    E2E_DIAG_MARKER,
    attach_page_diagnostics,
    ensure_e2e_diagnostic,
    format_playwright_failure,
)


class _FakePage:
    """Simule une page Playwright avec événements et évaluation DOM."""

    def __init__(self, dom_info: dict[str, object]) -> None:
        """Initialise les écouteurs et l'état retourné par evaluate."""
        self.handlers: dict[str, object] = {}
        self.timeout: int = 0
        self._dom_info = dom_info

    def set_default_timeout(self, ms: int) -> None:
        """Enregistre le délai d'attente configuré."""
        self.timeout = ms

    def on(self, event: str, callback: object) -> None:
        """Enregistre un gestionnaire d'événement navigateur."""
        self.handlers[event] = callback

    def evaluate(self, _script: str) -> dict[str, object]:
        """Retourne l'état simulé de la page."""
        return self._dom_info


class TestPlaywrightDiag(unittest.TestCase):
    """Vérifie la collecte JS/DOM et le formatage des échecs E2E."""

    def test_attach_and_format_playwright_failure(self) -> None:
        """Capture pageerror/console.error et structure le diagnostic E2E."""
        logs: list[str] = []
        page = _FakePage(
            {
                "url": "https://example.test",
                "init": True,
                "body": "<div id='root'>Erreur</div>",
            }
        )
        attach_page_diagnostics(page, logs, live=False, timeout_ms=5000)
        self.assertEqual(page.timeout, 5000)
        on_err = page.handlers["pageerror"]
        on_msg = page.handlers["console"]
        assert callable(on_err) and callable(on_msg)
        on_err("TypeError: null is not an object")
        on_msg(SimpleNamespace(type="log", text="ignored_info"))
        on_msg(SimpleNamespace(type="error", text="Failed to load resource"))

        try:
            raise AssertionError("Bouton introuvable")
        except AssertionError as exc:
            diag = format_playwright_failure(
                exc, logs, page, init_expr="window.__initOk"
            )

        self.assertIn(E2E_DIAG_MARKER, diag)
        self.assertIn("AssertionError: Bouton introuvable", diag)
        self.assertIn("[pageerror] TypeError: null is not an object", diag)
        self.assertIn("[console.error] Failed to load resource", diag)
        self.assertNotIn("ignored_info", diag)
        self.assertIn("URL=https://example.test | init=True", diag)
        self.assertIn("<div id='root'>Erreur</div>", diag)

        wrapped = format_e2e_failure_report("run_e2e_chromium.py", f"Trace\n{diag}")
        self.assertIn("ÉCHECS E2E (1/1) — run_e2e_chromium.py", wrapped)
        self.assertIn(E2E_DIAG_MARKER, wrapped)

    def test_ensure_e2e_diagnostic_wraps_raw_exception(self) -> None:
        """Encapsule toute exception brute sans double en-tête."""
        try:
            raise FileNotFoundError("Bundle manquant")
        except FileNotFoundError as exc:
            raw_diag = ensure_e2e_diagnostic(exc)
        self.assertIn(E2E_DIAG_MARKER, raw_diag)
        self.assertIn("FileNotFoundError: Bundle manquant", raw_diag)
        already = RuntimeError(raw_diag)
        self.assertEqual(ensure_e2e_diagnostic(already), raw_diag)


if __name__ == "__main__":
    unittest.main()
