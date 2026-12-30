# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests réels des échecs unittest/Node.js, ts_builder partiel et SyntaxError."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tests_runner.code_rules import check_directory_rules
from tests_runner.stage_tracker import ExecutionContext
from tests_runner.suite_delegates import run_node_tests, run_unittest_suite
from tests_runner.suite_helpers import find_node_binary
from tests_runner.ts_builder import run_ts_checks_and_build


class TestRealSuitesAndEdges(unittest.TestCase):
    """Vérifie les échecs réels de suites et les cas limites TS/AST."""

    def test_real_unittest_suite_captures_failure_and_error(self) -> None:
        """Exécute un worker unittest réel en échec et collecte les identifiants."""
        with tempfile.TemporaryDirectory() as tmp:
            tests_dir = Path(tmp, "tests")
            tests_dir.mkdir()
            (tests_dir / "test_ko.py").write_text(
                "import unittest\n"
                "class FailingCase(unittest.TestCase):\n"
                "    def test_assert_ko(self):\n"
                "        self.assertEqual(1, 2)\n"
                "    def test_error_ko(self):\n"
                "        raise KeyError('cle_absente')\n",
                encoding="utf-8",
            )
            failed: list[str] = []
            buf = io.StringIO()
            with redirect_stdout(buf):
                total, fail_cnt, diag = run_unittest_suite(
                    str(tests_dir), tmp, "SuiteKO", failed_collector=failed
                )
            self.assertEqual((total, fail_cnt), (2, 2))
            self.assertEqual(len(failed), 2)
            self.assertIn("ÉCHECS SuiteKO (2/2)", diag)
            self.assertIn("AssertionError: 1 != 2", diag)
            self.assertIn("KeyError: 'cle_absente'", diag)

    def test_real_node_suite_runs_pass_and_fail_specs(self) -> None:
        """Exécute un vrai fichier *.test.js via node --test (succès et échec)."""
        node_bin = find_node_binary()
        if not node_bin:
            self.skipTest("Node.js absent")
        with tempfile.TemporaryDirectory() as tmp:
            tests_dir = Path(tmp, "tests")
            tests_dir.mkdir()
            (tests_dir / "real.test.js").write_text(
                "import test from 'node:test';\n"
                "import assert from 'node:assert';\n"
                "test('cas ok', () => { assert.strictEqual(2 + 2, 4); });\n"
                "test('cas ko', () => { assert.strictEqual(2 + 2, 5); });\n",
                encoding="utf-8",
            )
            failed: list[str] = []
            buf = io.StringIO()
            with redirect_stdout(buf):
                total, fail_cnt, diag = run_node_tests(
                    str(tests_dir), label="NodeReal", failed_collector=failed
                )
            self.assertEqual((total, fail_cnt), (2, 1))
            self.assertEqual(failed, ["[NodeReal] cas ko"])
            self.assertIn("ÉCHECS NodeReal (1/2)", diag)

    def test_ts_builder_build_only_and_missing_npm(self) -> None:
        """Vérifie build seul sans typecheck et le diagnostic si npm est absent."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tests_dir = root / "Web" / "tests"
            tests_dir.mkdir(parents=True)
            (root / "Web" / "package.json").write_text(
                json.dumps({"scripts": {"build": "node build.mjs"}}),
                encoding="utf-8",
            )
            ctx = ExecutionContext(project_root=tmp)
            with patch("tests_runner.ts_builder.find_npm_binary", return_value=None):
                ok_no_npm, diag_no_npm = run_ts_checks_and_build(
                    ctx, "Web", str(tests_dir)
                )
            self.assertFalse(ok_no_npm)
            self.assertIn("npm introuvable", diag_no_npm)

            ctx_ok = ExecutionContext(project_root=tmp)
            with (
                patch("tests_runner.ts_builder.find_npm_binary", return_value="npm"),
                patch(
                    "tests_runner.ts_builder.subprocess.run",
                    return_value=subprocess.CompletedProcess([], 0, "built", ""),
                ),
            ):
                ok_build, diag_build = run_ts_checks_and_build(
                    ctx_ok, "Web", str(tests_dir)
                )
            self.assertTrue(ok_build)
            self.assertEqual(diag_build, "")
            self.assertIn(
                "vérification TypeScript (Web) : non exécutés", ctx_ok.stages.lines
            )
            self.assertIn("build TypeScript (Web) : ok", ctx_ok.stages.lines)

    def test_code_rules_handles_syntax_error_with_autofix(self) -> None:
        """Signale SyntaxError proprement sans planter même avec auto_fix=True."""
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp, "broken_syntax.py")
            broken.write_text("def invalid(:\n    pass\n", encoding="utf-8")
            issues = check_directory_rules(tmp, require_spdx=True, auto_fix=True)
            self.assertTrue(any("SyntaxError" in msg for msg in issues))


if __name__ == "__main__":
    unittest.main()
