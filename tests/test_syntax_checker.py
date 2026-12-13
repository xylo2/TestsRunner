# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires du contrôle syntaxique préalable Python et Node.js."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tests_runner.runner import ClipboardTestRunner
from tests_runner.syntax_checker import (
    check_node_syntax,
    check_python_syntax,
    has_node_test_files,
)


class TestSyntaxChecker(unittest.TestCase):
    """Vérifie le blocage des suites lorsque la syntaxe est invalide."""

    def test_check_python_syntax_valid_and_broken(self) -> None:
        """Accepte un fichier valide et signale une SyntaxError."""
        with tempfile.TemporaryDirectory() as tmp:
            ok_file = Path(tmp, "ok_mod.py")
            ok_file.write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
            count_ok, errs_ok = check_python_syntax([tmp], tmp)
            self.assertEqual(count_ok, 1)
            self.assertEqual(errs_ok, [])
            bad_file = Path(tmp, "bad_mod.py")
            bad_file.write_text("def broken(:\n    pass\n", encoding="utf-8")
            count_bad, errs_bad = check_python_syntax([tmp], tmp)
            self.assertEqual(count_bad, 2)
            self.assertEqual(len(errs_bad), 1)
            self.assertIn("bad_mod.py", errs_bad[0])

    def test_check_node_syntax_and_has_node_test_files(self) -> None:
        """Vérifie node --check en succès, en erreur et la détection JS."""
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(has_node_test_files(tmp))
            js_test = Path(tmp, "sample.test.js")
            js_test.write_text("const x = ;\n", encoding="utf-8")
            self.assertTrue(has_node_test_files(tmp))

            def fake_ok(cmd, **kwargs):
                """Simule un retour node --check sans erreur."""
                return subprocess.CompletedProcess(cmd, 0, "", "")

            def fake_ko(cmd, **kwargs):
                """Simule un retour node --check en SyntaxError."""
                return subprocess.CompletedProcess(
                    cmd, 1, "", "SyntaxError: Unexpected token ';'\n"
                )

            with patch(
                "tests_runner.syntax_checker.subprocess.run", side_effect=fake_ok
            ):
                cnt_ok, errs_ok = check_node_syntax([tmp], tmp, node_bin="node")
            self.assertEqual((cnt_ok, errs_ok), (1, []))
            with patch(
                "tests_runner.syntax_checker.subprocess.run", side_effect=fake_ko
            ):
                cnt_ko, errs_ko = check_node_syntax([tmp], tmp, node_bin="node")
            self.assertEqual(cnt_ko, 1)
            self.assertIn("SyntaxError", errs_ko[0])

    def test_runner_skips_python_suite_when_syntax_broken(self) -> None:
        """Empêche l'exécution unittest si un fichier Python est cassé."""
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = Path(tmp, "src")
            tests_dir = Path(tmp, "tests")
            src_dir.mkdir(parents=True)
            tests_dir.mkdir(parents=True)
            (src_dir / "broken.py").write_text("def oops(:\n", encoding="utf-8")
            (tests_dir / "test_demo.py").write_text(
                "def test_ok():\n    assert 1 == 1\n", encoding="utf-8"
            )
            rep_path = os.path.join(tmp, "rep.txt")
            runner = ClipboardTestRunner(
                project_root=tmp,
                use_clipboard=False,
                skip_audit=True,
                report_file=rep_path,
            )
            with patch("tests_runner.runner.run_unittest_suite") as mock_py:
                rc = runner.run()
            self.assertEqual(rc, 1)
            self.assertEqual(mock_py.call_count, 0)
            rep_txt = Path(rep_path).read_text(encoding="utf-8")
            self.assertIn("SYNTAXE PYTHON KO", rep_txt)

    def test_runner_skips_node_suite_when_node_check_fails(self) -> None:
        """Empêche l'exécution node --test si node --check échoue."""
        with tempfile.TemporaryDirectory() as tmp:
            tests_dir = Path(tmp, "tests")
            tests_dir.mkdir(parents=True)
            (tests_dir / "app.test.js").write_text(
                "const broken = ;\n", encoding="utf-8"
            )
            rep_path = os.path.join(tmp, "rep_js.txt")
            runner = ClipboardTestRunner(
                project_root=tmp,
                use_clipboard=False,
                skip_audit=True,
                report_file=rep_path,
            )
            with (
                patch(
                    "tests_runner.runner.check_node_syntax",
                    return_value=(1, ["tests/app.test.js: SyntaxError"]),
                ),
                patch("tests_runner.runner.run_node_tests") as mock_js,
            ):
                rc = runner.run()
            self.assertEqual(rc, 1)
            self.assertEqual(mock_js.call_count, 0)
            rep_txt = Path(rep_path).read_text(encoding="utf-8")
            self.assertIn("SYNTAXE NODE KO", rep_txt)


if __name__ == "__main__":
    unittest.main()
