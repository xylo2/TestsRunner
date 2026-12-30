# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires pour suite_executor, coverage_report et runner."""

from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import tempfile
import trace
from typing import List
import unittest
from unittest.mock import patch

from tests_runner.coverage_report import (
    CoverageReporter,
    CoverageRow,
    get_executable_lines,
)
from tests_runner.runner import ClipboardTestRunner, run_cli
from tests_runner.suite_executor import (
    filter_suite_by_ids,
    run_node_tests,
    run_unittest_suite,
    truncate_diagnostic,
)


class TestSuitesAndCoverage(unittest.TestCase):
    """Vérifie le filtrage, JS/Python, troncature et couverture."""

    def test_truncate_diagnostic(self) -> None:
        """Vérifie la troncature conservant le début et la fin."""
        short_msg: str = "court"
        self.assertEqual(truncate_diagnostic(short_msg, 50), short_msg)
        long_msg: str = ("A" * 60) + ("B" * 60)
        truncated: str = truncate_diagnostic(long_msg, max_chars=40)
        self.assertIn("caractères tronqués", truncated)
        self.assertTrue(truncated.startswith("A" * 20))
        self.assertTrue(truncated.endswith("B" * 20))

    def test_filter_suite_by_ids(self) -> None:
        """Vérifie le filtrage récursif par identifiant, suffixe qualifié ou _FailedTest."""

        class SampleCase(unittest.TestCase):
            """Cas de test factice."""

            def test_one(self) -> None:
                """Test un."""

            def test_two(self) -> None:
                """Test deux."""

        suite = unittest.TestSuite([SampleCase("test_one"), SampleCase("test_two")])
        self.assertEqual(filter_suite_by_ids(suite, []).countTestCases(), 2)
        filtered = filter_suite_by_ids(suite, ["test_two"])
        self.assertEqual(filtered.countTestCases(), 1)
        prefixed_id: str = f"watch_clipboard.{SampleCase('test_one').id()}"
        self.assertEqual(filter_suite_by_ids(suite, [prefixed_id]).countTestCases(), 1)
        mod_prefix: str = SampleCase("test_one").id().rsplit(".", 2)[0]
        failed_loader_id: str = f"unittest.loader._FailedTest.{mod_prefix}"
        self.assertEqual(
            filter_suite_by_ids(suite, [failed_loader_id]).countTestCases(), 2
        )

    def test_live_progress_output_on_stdout(self) -> None:
        """Vérifie l'émission en direct [i/N] sur stdout pendant run_unittest_suite."""
        with tempfile.TemporaryDirectory() as tmp:
            tests_dir = Path(tmp, "tests")
            tests_dir.mkdir(parents=True)
            test_code = (
                "import unittest\n"
                "class DemoCase(unittest.TestCase):\n"
                "    def test_alpha(self): pass\n"
                "    def test_beta(self): pass\n"
            )
            (tests_dir / "test_demo.py").write_text(test_code, encoding="utf-8")
            captured = io.StringIO()
            with redirect_stdout(captured):
                total, failed, diag = run_unittest_suite(str(tests_dir), tmp, "Demo")
            out_txt: str = captured.getvalue()
            self.assertEqual((total, failed, diag), (2, 0, ""))
            self.assertIn("Demo/core (1 fichiers)", out_txt)

    def test_run_node_tests_mocked(self) -> None:
        """Vérifie l'exécution JS simulée en succès, en échec et avec filtre."""
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(run_node_tests(tmp, "JS"), (0, 0, ""))
            Path(tmp, "sample.test.js").write_text(
                'test("mon test js", () => {});\n', encoding="utf-8"
            )
            seen_cmds: List[List[str]] = []

            def ok_runner(cmd, **kwargs):
                """Simule un succès node --test."""
                seen_cmds.append(list(cmd))
                return subprocess.CompletedProcess(cmd, 0, "ok", "")

            def ko_runner(cmd, **kwargs):
                """Simule un échec node --test."""
                return subprocess.CompletedProcess(cmd, 1, "", "AssertErr")

            with patch(
                "tests_runner.suite_executor.find_node_binary",
                return_value="node",
            ):
                res_ok = run_node_tests(tmp, "JS", runner_fn=ok_runner)
                self.assertEqual(res_ok, (1, 0, ""))
                res_skip = run_node_tests(
                    tmp, "JS", runner_fn=ok_runner, test_filter=["autre_test"]
                )
                self.assertEqual(res_skip, (0, 0, ""))
                res_filt = run_node_tests(
                    tmp, "JS", runner_fn=ok_runner, test_filter=["mon test js"]
                )
                self.assertEqual(res_filt, (1, 0, ""))
                self.assertIn("--test-name-pattern", seen_cmds[-1])
                cnt, fail, diag = run_node_tests(tmp, "JS", runner_fn=ko_runner)
                self.assertEqual((cnt, fail), (1, 1))
                self.assertIn("ÉCHECS JS", diag)

    def test_parallel_core_and_gui_batches_combine_coverage(self) -> None:
        """Vérifie la fusion de couverture entre workers parallèles core et gui."""
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = Path(tmp, "src")
            tests_dir = Path(tmp, "tests")
            src_dir.mkdir(parents=True)
            tests_dir.mkdir(parents=True)
            (src_dir / "dual.py").write_text(
                "# SPDX-License-Identifier: GPL-3.0-or-later\n"
                '"""Module dual core/gui."""\n\n'
                "def part_core() -> int:\n"
                '    """Branche core."""\n'
                "    return 1\n\n"
                "def part_gui() -> int:\n"
                '    """Branche gui."""\n'
                "    return 2\n",
                encoding="utf-8",
            )
            (tests_dir / "test_c.py").write_text(
                "import unittest\nfrom dual import part_core\n"
                "class TC(unittest.TestCase):\n"
                "    def test_c(self): self.assertEqual(part_core(), 1)\n",
                encoding="utf-8",
            )
            (tests_dir / "test_g.py").write_text(
                "import sys, types, unittest\n"
                'sys.modules.setdefault("tkinter", types.ModuleType("tkinter"))\n'
                "import tkinter  # noqa: F401\n"
                "from dual import part_gui\n"
                "class TG(unittest.TestCase):\n"
                "    def test_g(self): self.assertEqual(part_gui(), 2)\n",
                encoding="utf-8",
            )
            cov_path: str = os.path.join(tmp, "cov.txt")
            runner = ClipboardTestRunner(
                project_root=tmp,
                use_clipboard=False,
                coverage_file=cov_path,
                min_coverage=100.0,
            )
            self.assertEqual(runner.run(), 0)
            self.assertIn("100.0%", Path(cov_path).read_text(encoding="utf-8"))

    def test_unittest_warnings_and_failure_clipboard(self) -> None:
        """Vérifie warnings, multi-suites et copie presse-papier."""
        with tempfile.TemporaryDirectory() as tmp:
            toml_txt = (
                "[tool.tests-runner]\n"
                'suites = ["pkg_a"]\n'
                "fail_on_warnings = true\n"
                "min_coverage = 99.0\n"
            )
            Path(tmp, "pyproject.toml").write_text(toml_txt, encoding="utf-8")
            src_pkg = Path(tmp, "pkg_a")
            tests_pkg = src_pkg / "tests"
            tests_pkg.mkdir(parents=True)
            mod_code = (
                "# SPDX-License-Identifier: GPL-3.0-or-later\n"
                '"""Module avec branche non couverte."""\n\n'
                "def branch(flag: bool) -> int:\n"
                '    """Retourne 1 ou 2."""\n'
                "    if flag:\n"
                "        return 1\n"
                "    return 2\n"
            )
            (src_pkg / "mod.py").write_text(mod_code, encoding="utf-8")
            test_code = (
                "import unittest, warnings\n"
                "from pkg_a.mod import branch\n"
                "class T(unittest.TestCase):\n"
                "    def test_branch(self):\n"
                '        warnings.warn("alerte test", UserWarning)\n'
                "        self.assertEqual(branch(True), 1)\n"
            )
            (tests_pkg / "test_mod.py").write_text(test_code, encoding="utf-8")
            copied: List[str] = []
            cov_file: str = os.path.join(tmp, "cov.txt")
            runner = ClipboardTestRunner(
                project_root=tmp,
                use_clipboard=True,
                coverage_file=cov_file,
                clipboard_fn=copied.append,
            )
            rc: int = runner.run()
            self.assertEqual(rc, 1)
            self.assertEqual(len(copied), 1)
            lead_clip: str = next(iter(copied))
            self.assertIn("WARNINGS pkg_a", lead_clip)
            self.assertIn("Couverture insuffisante", lead_clip)

    def test_coverage_reporter_and_cli_success(self) -> None:
        """Vérifie CoverageReporter et un cycle CLI complet réussi."""
        row_empty = CoverageRow("empty.py", 0, 0, [])
        self.assertEqual(row_empty.rate, 100.0)
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = os.path.join(tmp, "src")
            tests_dir = os.path.join(tmp, "tests")
            os.makedirs(src_dir)
            os.makedirs(tests_dir)
            calc_path = os.path.join(src_dir, "calc.py")
            calc_code = (
                "# SPDX-License-Identifier: GPL-3.0-or-later\n"
                '"""Module calcul."""\n\n'
                "def add(a: int, b: int) -> int:\n"
                '    """Additionne deux entiers."""\n'
                "    return a + b\n"
            )
            Path(calc_path).write_text(calc_code, encoding="utf-8")
            self.assertEqual(get_executable_lines(calc_path), {4, 6})
            tst_code = (
                "import unittest\nfrom calc import add\n"
                "class T(unittest.TestCase):\n"
                "    def test_add(self):\n"
                "        self.assertEqual(add(2, 3), 5)\n"
            )
            Path(tests_dir, "test_calc.py").write_text(tst_code, encoding="utf-8")
            rep_path = os.path.join(tmp, "report.txt")
            cov_path = os.path.join(tmp, "cov.txt")
            cli_args = [
                "--no-clipboard",
                "--report-file",
                rep_path,
                "--coverage-file",
                cov_path,
                "--min-coverage",
                "85",
            ]
            self.assertEqual(run_cli(tmp, cli_args), 0)
            self.assertIn("SUCCÈS", Path(rep_path).read_text(encoding="utf-8"))
            tracer = trace.Trace(count=1, trace=0)
            reporter = CoverageReporter([src_dir], tmp, tracer)
            self.assertIn("calc.py", reporter.format_report())


if __name__ == "__main__":
    unittest.main()
