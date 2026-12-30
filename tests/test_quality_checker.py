# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires de l'audit statique de qualité des tests."""

import os
from pathlib import Path
import tempfile
import unittest

from tests_runner.runner import ClipboardTestRunner
from tests_runner.test_quality_checker import check_test_quality


class TestQualityChecker(unittest.TestCase):
    """Vérifie la détection des tests sans assertion, mocks et triviaux."""

    def test_detects_assertion_free_trivial_and_mock_abuse(self) -> None:
        """Signale les 3 anti-patrons tout en acceptant un test valide."""
        with tempfile.TemporaryDirectory() as tmp:
            t_dir = Path(tmp, "tests")
            t_dir.mkdir(parents=True)
            sample = (
                "import os, unittest\n"
                "from unittest.mock import MagicMock, patch\n\n"
                "class SampleTests(unittest.TestCase):\n"
                "    def test_no_assert(self):\n"
                "        x = 1 + 1\n\n"
                "    def test_only_trivial(self):\n"
                "        self.assertIsNotNone(object())\n"
                "        self.assertTrue(True)\n\n"
                "    def test_mock_abuse(self):\n"
                "        m1 = MagicMock()\n"
                "        with patch.object(os, 'getcwd', return_value='/tmp'):\n"
                "            m1()\n"
                "        m1.assert_called_once()\n"
                "        self.assertEqual(1, 1)\n\n"
                "    def test_valid_behavior(self):\n"
                "        m = MagicMock()\n"
                "        m()\n"
                "        m.assert_called_once()\n"
                "        with self.assertRaises(ValueError):\n"
                "            int('abc')\n"
                "        self.assertEqual(int('42'), 42)\n"
            )
            (t_dir / "test_sample.py").write_text(sample, encoding="utf-8")
            findings = check_test_quality([str(t_dir)], tmp)
            self.assertEqual(len(findings), 3)
            self.assertTrue(any("test sans assertion" in f for f in findings))
            self.assertTrue(any("assertions triviales" in f for f in findings))
            self.assertTrue(any("2 mocks > 1 assertions" in f for f in findings))

    def test_runner_blocking_vs_warning_config(self) -> None:
        """Vérifie fail_on_weak_tests et audit_test_quality dans pyproject.toml."""
        with tempfile.TemporaryDirectory() as tmp:
            t_dir = Path(tmp, "tests")
            t_dir.mkdir(parents=True)
            (t_dir / "test_weak.py").write_text(
                "def test_empty_func():\n    x = 123\n",
                encoding="utf-8",
            )
            rep_block = os.path.join(tmp, "rep_block.txt")
            runner_block = ClipboardTestRunner(
                project_root=tmp,
                use_clipboard=False,
                report_file=rep_block,
            )
            self.assertEqual(runner_block.run(), 1)
            self.assertIn(
                "test sans assertion",
                Path(rep_block).read_text(encoding="utf-8"),
            )

            Path(tmp, "pyproject.toml").write_text(
                "[tool.tests-runner]\nfail_on_weak_tests = false\n",
                encoding="utf-8",
            )
            rep_warn = os.path.join(tmp, "rep_warn.txt")
            runner_warn = ClipboardTestRunner(
                project_root=tmp,
                use_clipboard=False,
                report_file=rep_warn,
            )
            self.assertEqual(runner_warn.run(), 0)
            self.assertIn(
                "SUCCÈS",
                Path(rep_warn).read_text(encoding="utf-8"),
            )

            Path(tmp, "pyproject.toml").write_text(
                "[tool.tests-runner]\naudit_test_quality = false\n",
                encoding="utf-8",
            )
            runner_off = ClipboardTestRunner(
                project_root=tmp,
                use_clipboard=False,
            )
            self.assertEqual(runner_off.run(), 0)

    def test_detects_compacted_python_and_js_lines(self) -> None:
        from tests_runner.code_rules import check_directory_rules

        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "compact_py.py").write_text(
                "# SPDX-License-Identifier: GPL-3.0-or-later\n"
                '"""Mod."""\n\n'
                "def f(x):\n"
                '    """Doc."""\n'
                "    a = 1; b = 2\n"
                "    if x: return a + b\n",
                encoding="utf-8",
            )
            Path(tmp, "compact_js.js").write_text(
                "// SPDX-License-Identifier: GPL-3.0-or-later\n"
                "const a = 1; const b = 2; const c = 3; const d = 4; const e = 5; const f = 6; const g = 7;\n",
                encoding="utf-8",
            )
            violations = check_directory_rules(tmp, require_spdx=True)
            joined = "\n".join(violations)
            self.assertIn("plusieurs instructions compactées", joined)
            self.assertIn("bloc 'if' compacté", joined)
            self.assertIn("ligne JavaScript compactée", joined)


if __name__ == "__main__":
    unittest.main()
