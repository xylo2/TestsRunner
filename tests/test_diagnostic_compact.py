# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires pour diagnostic_compact et <stem>.summary.log."""

from pathlib import Path
import tempfile
import unittest

from tests_runner.diagnostic_compact import (
    build_ai_log_path,
    group_quality_lines,
    write_ai_log,
)


class TestDiagnosticCompact(unittest.TestCase):
    """Vérifie le regroupement qualité et l'export .summary.log."""

    def test_group_quality_lines_merges_file_and_reason(self) -> None:
        """Regroupe les lignes répétées par fichier et motif normalisé."""
        raw = [
            "token_budget.js (ligne 179): ligne JavaScript compactée (132 car.)",
            "token_budget.js (ligne 182): ligne JavaScript compactée (166 car.)",
            "watcher_start_dialog.js::clearBar (ligne 82): commentaire de fonction manquant",
            "watcher_start_dialog.js::onKey (ligne 83): commentaire de fonction manquant",
            "Message libre sans motif",
        ]
        grouped = group_quality_lines(raw)
        self.assertEqual(len(grouped), 3)
        self.assertEqual(
            grouped[0],
            "token_budget.js: ligne JavaScript compactée (> max car.) (2) [179, 182]",
        )
        self.assertEqual(
            grouped[1],
            "watcher_start_dialog.js: commentaire de fonction manquant (2) [clearBar:82, onKey:83]",
        )
        self.assertEqual(grouped[2], "Message libre sans motif")

    def test_write_ai_log_preserves_full_failure_trace(self) -> None:
        """Crée <stem>.summary.log sans tronquer les stacktraces KO."""
        with tempfile.TemporaryDirectory() as tmp:
            console_log = Path(tmp, "logs", "console.log")
            expected_path = build_ai_log_path(str(console_log))
            self.assertEqual(expected_path.name, "console.summary.log")
            long_trace = "AssertionError: detail\n" + ("  at frame\n" * 600)
            written = write_ai_log(
                str(console_log), "ÉCHEC (1/10 tests KO)", [long_trace]
            )
            self.assertEqual(written, expected_path)
            content = written.read_text(encoding="utf-8")
            self.assertIn("ÉCHEC (1/10 tests KO)", content)
            self.assertEqual(content.count("  at frame"), 600)


if __name__ == "__main__":
    unittest.main()
