# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires pour console_tee et display_formatter."""

import os
from pathlib import Path
import sys
import tempfile
import unittest

from tests_runner.console_tee import ConsoleLogSession, ConsoleTeeStream, strip_ansi
from tests_runner.diagnostic_compact import build_ai_log_path
from tests_runner.display_formatter import (
    format_failure_summary,
    format_group_header,
    format_test_event,
    should_use_color,
)


class TestConsoleDisplay(unittest.TestCase):
    """Vérifie la purge ANSI, le tee console et le formatage coloré."""

    def test_strip_ansi_and_console_log_session(self) -> None:
        """Duplique stdout et stderr dans le fichier log sans codes ANSI."""
        colored: str = "\x1b[32m✔\x1b[0m [1/2] test_demo"
        self.assertEqual(strip_ansi(colored), "✔ [1/2] test_demo")
        with tempfile.TemporaryDirectory() as tmp:
            log_file: Path = Path(tmp, "logs", "console.log")
            with ConsoleLogSession(str(log_file)):
                print(colored, flush=True)
                print("stderr_warn", file=sys.stderr, flush=True)
            saved: str = log_file.read_text(encoding="utf-8")
            self.assertEqual(saved, "✔ [1/2] test_demo\nstderr_warn\n")

    def test_console_tee_stream_flush_and_write_on_closed_file(self) -> None:
        """Ignore ValueError si flush() ou write() est appelé après fermeture."""
        with tempfile.TemporaryDirectory() as tmp:
            target_path: Path = Path(tmp, "target.txt")
            log_path: Path = Path(tmp, "log.txt")
            target_f = target_path.open("w", encoding="utf-8")
            log_f = log_path.open("w", encoding="utf-8")
            tee = ConsoleTeeStream(target_f, log_f)
            log_f.close()
            tee.flush()
            self.assertEqual(tee.write("message apres fermeture\n"), 24)
            target_f.close()
            tee.flush()
            self.assertTrue(log_f.closed)
            self.assertTrue(target_f.closed)

    def test_console_log_session_captures_unhandled_exception(self) -> None:
        """Enregistre le traceback dans .log et .summary.log en cas de crash."""
        with tempfile.TemporaryDirectory() as tmp:
            log_file: Path = Path(tmp, "logs", "crash.log")
            with self.assertRaises(RuntimeError):
                with ConsoleLogSession(str(log_file)):
                    raise RuntimeError("boom_in_runner")
            saved: str = log_file.read_text(encoding="utf-8")
            self.assertIn("RuntimeError: boom_in_runner", saved)
            summary_txt: str = build_ai_log_path(str(log_file)).read_text(
                encoding="utf-8"
            )
            self.assertIn("ERREUR CRITIQUE (RuntimeError)", summary_txt)
            self.assertIn("boom_in_runner", summary_txt)

    def test_should_use_color_respects_env_flags(self) -> None:
        """Priorise NO_COLOR sur FORCE_COLOR=1."""
        prev_no = os.environ.get("NO_COLOR")
        prev_force = os.environ.get("FORCE_COLOR")
        try:
            os.environ.pop("NO_COLOR", None)
            os.environ["FORCE_COLOR"] = "1"
            self.assertTrue(should_use_color())
            os.environ["NO_COLOR"] = "1"
            self.assertFalse(should_use_color())
        finally:
            if prev_no is None:
                os.environ.pop("NO_COLOR", None)
            else:
                os.environ["NO_COLOR"] = prev_no
            if prev_force is None:
                os.environ.pop("FORCE_COLOR", None)
            else:
                os.environ["FORCE_COLOR"] = prev_force

    def test_formatters_and_failure_summary(self) -> None:
        """Formate en-têtes, pictos d'état et récapitulatif final."""
        prev_no = os.environ.get("NO_COLOR")
        prev_force = os.environ.get("FORCE_COLOR")
        try:
            os.environ.pop("NO_COLOR", None)
            os.environ["FORCE_COLOR"] = "1"
            hdr: str = format_group_header("SuiteA", "2 fichiers")
            self.assertIn("\x1b[36m", hdr)
            self.assertIn("SuiteA (2 fichiers)", strip_ansi(hdr))
            ok_ln: str = format_test_event(1, 3, "test_ok", "ok")
            skip_ln: str = format_test_event(2, 3, "test_sk", "skip", "raison")
            fail_ln: str = format_test_event(3, 0, "test_ko", "fail")
            self.assertIn("\x1b[32m✔\x1b[0m [1/3] test_ok", ok_ln)
            self.assertIn("\x1b[33m⚠\x1b[0m [2/3] test_sk (raison)", skip_ln)
            self.assertIn("\x1b[31m✖\x1b[0m [3] test_ko", fail_ln)
            self.assertEqual(format_failure_summary([]), "")
            summary: str = format_failure_summary(["[SuiteA] test_ko"])
            self.assertIn("RÉCAPITULATIF DES ÉCHECS (1)", strip_ansi(summary))
            self.assertIn("✖ [SuiteA] test_ko", strip_ansi(summary))
        finally:
            if prev_no is None:
                os.environ.pop("NO_COLOR", None)
            else:
                os.environ["NO_COLOR"] = prev_no
            if prev_force is None:
                os.environ.pop("FORCE_COLOR", None)
            else:
                os.environ["FORCE_COLOR"] = prev_force


if __name__ == "__main__":
    unittest.main()
