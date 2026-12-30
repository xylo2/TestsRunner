# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires pour diagnostic_compact et <stem>.summary.log."""

from contextlib import redirect_stdout
import io
from pathlib import Path
import tempfile
import unittest

from tests_runner.diagnostic_compact import (
    append_audit_blocks,
    build_ai_log_path,
    emit_runner_report,
    format_stage_line,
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
            "watcher_start_dialog.js::clearBar (ligne 82): commentaire manquant",
            "watcher_start_dialog.js::onKey (ligne 83): commentaire manquant",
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
            "watcher_start_dialog.js: commentaire manquant (2) [clearBar:82, onKey:83]",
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

    def test_size_warnings_shown_on_success_and_hidden_on_failure(self) -> None:
        """Affiche fonctions et fichiers en succès et les masque en échec."""
        sample_warns = [
            "tests_runner/cli_args.py::run_suites (ligne 33): 36 lignes > 35",
            "tests_runner/code_rules.py: 216 lignes >= 210 (max 250)",
        ]
        blocks_ok: list[str] = []
        append_audit_blocks([], sample_warns, blocks_ok)
        out_ok = io.StringIO()
        with redirect_stdout(out_ok):
            rc_ok = emit_runner_report(
                5,
                0,
                [],
                [],
                blocks_ok,
                "",
                None,
                None,
                False,
                lambda _: None,
                lambda t: t,
            )
        txt_ok = out_ok.getvalue()
        self.assertEqual(rc_ok, 0)
        self.assertIn("Fonctions à surveiller (warning > 35 lignes, max 50) :", txt_ok)
        self.assertIn("tests_runner/cli_args.py::run_suites (36 lignes)", txt_ok)
        self.assertIn(
            "Fichiers à surveiller (warning >= 210 lignes, max 250) :", txt_ok
        )
        self.assertIn("tests_runner/code_rules.py (216 lignes)", txt_ok)
        blocks_ko: list[str] = []
        append_audit_blocks(["err.py: SPDX manquant"], sample_warns, blocks_ko)
        out_ko = io.StringIO()
        with redirect_stdout(out_ko):
            rc_ko = emit_runner_report(
                5,
                1,
                ["err.py: SPDX manquant"],
                [],
                blocks_ko,
                "",
                None,
                None,
                False,
                lambda _: None,
                lambda t: t,
            )
        self.assertEqual(rc_ko, 1)
        self.assertNotIn("AVERTISSEMENTS TAILLE", out_ko.getvalue())
        self.assertIn("ERREURS QUALITÉ CODE", out_ko.getvalue())

    def test_size_errors_grouped_into_functions_and_files(self) -> None:
        """Sépare les erreurs de taille en sous-sections avec seuils configurés."""
        sample_errs = [
            "err.py: SPDX manquant",
            "big.js: 310 lignes > 300",
            "panel.js::open (ligne 123): 77 lignes > 65",
        ]
        custom_cfg = {"max_file_lines": 300, "max_function_lines": 65}
        blocks: list[str] = []
        append_audit_blocks(sample_errs, [], blocks, config=custom_cfg)
        rendered: str = "\n\n".join(blocks)
        self.assertIn("=== ERREURS QUALITÉ CODE ===", rendered)
        self.assertIn("  - err.py: SPDX manquant", rendered)
        self.assertIn(
            "Fonctions trop longues (erreur > 65 lignes) :\n  - panel.js::open (77 lignes)",
            rendered,
        )
        self.assertIn(
            "Fichiers trop longs (erreur > 300 lignes — vérifie ta méthode", rendered
        )
        self.assertIn("  - big.js (310 lignes)", rendered)

    def test_stage_lines_rendered_in_summary_report_and_stdout(self) -> None:
        """Inclut le statut par dossier dans stdout, report et summary.log."""
        stages = [
            format_stage_line("tests sur la syntaxe des fichiers .py (app)", "ok"),
            format_stage_line("tests python (app)", "ok"),
            format_stage_line("tests sur la syntaxe node (app)", "non exécutés"),
            format_stage_line("tests node (app)", "non exécutés"),
            format_stage_line("tests e2e", "ko", "AssertionError: titre"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            con_log = Path(tmp, "tools_console.log")
            rep_log = Path(tmp, "report.txt")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = emit_runner_report(
                    2,
                    1,
                    [],
                    [],
                    [],
                    "",
                    str(con_log),
                    str(rep_log),
                    False,
                    lambda _: None,
                    lambda t: t,
                    stage_lines=stages,
                )
            self.assertEqual(rc, 1)
            sum_txt = build_ai_log_path(str(con_log)).read_text(encoding="utf-8")
            for target in (
                buf.getvalue(),
                rep_log.read_text(encoding="utf-8"),
                sum_txt,
            ):
                self.assertIn(
                    "tests sur la syntaxe des fichiers .py (app) : ok", target
                )
                self.assertIn("tests python (app) : ok", target)
                self.assertIn("tests node (app) : non exécutés", target)
                self.assertIn("tests e2e : ko\n  AssertionError: titre", target)


if __name__ == "__main__":
    unittest.main()
