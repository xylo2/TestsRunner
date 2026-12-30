# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires et d'intégration pour la chaîne TypeScript et TOML."""

import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tests_runner.config_loader import _parse_simple_toml
from tests_runner.runner import ClipboardTestRunner


class TestTsBuilderCascade(unittest.TestCase):
    """Vérifie l'exécution en cascade typecheck -> build -> tests Node."""

    def _create_ts_project(self, root: Path, has_typecheck: bool = True) -> Path:
        """Crée un projet minimal avec une suite TypeScript et un faux npm."""
        src_dir: Path = root / "src"
        src_dir.mkdir(parents=True, exist_ok=True)
        (src_dir / "__init__.py").write_text(
            '# SPDX-License-Identifier: GPL-3.0-or-later\n"""Pkg."""\n',
            encoding="utf-8",
        )
        venv_bin: Path = root / ".venv" / ("Scripts" if os.name == "nt" else "bin")
        venv_bin.mkdir(parents=True, exist_ok=True)
        npm_path: Path = venv_bin / ("npm.cmd" if os.name == "nt" else "npm")
        npm_path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        npm_path.chmod(npm_path.stat().st_mode | stat.S_IEXEC)
        suite_dir: Path = root / "WebExt"
        tests_dir: Path = suite_dir / "tests"
        tests_dir.mkdir(parents=True, exist_ok=True)
        scripts = {"build": "node build.mjs"}
        if has_typecheck:
            scripts["typecheck"] = "tsc --noEmit"
        (suite_dir / "package.json").write_text(
            json.dumps({"name": "web-ext", "scripts": scripts}),
            encoding="utf-8",
        )
        (tests_dir / "sample.test.js").write_text(
            "// SPDX-License-Identifier: GPL-3.0-or-later\n"
            'import test from "node:test";\n'
            'test("ok", () => {});\n',
            encoding="utf-8",
        )
        (root / "pyproject.toml").write_text(
            '[tool.tests-runner]\nsuites = ["WebExt"]\n',
            encoding="utf-8",
        )
        return suite_dir

    def test_typecheck_ko_skips_build_and_node_tests(self) -> None:
        """Un échec typecheck bloque le build, les tests Node et logge le KO."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._create_ts_project(root, has_typecheck=True)
            log_file = root / "out.log"
            calls: list[list[str]] = []

            def fake_subproc(
                cmd: list[str], **_kw: object
            ) -> subprocess.CompletedProcess[str]:
                calls.append(cmd)
                return subprocess.CompletedProcess(
                    cmd, 2, stdout="src/index.ts(1,5): error TS2322", stderr=""
                )

            with (
                patch(
                    "tests_runner.ts_builder.subprocess.run", side_effect=fake_subproc
                ),
                patch("tests_runner.stage_tracker.run_node_tests") as mock_node,
            ):
                runner = ClipboardTestRunner(
                    str(root),
                    use_clipboard=False,
                    no_format=True,
                    console_log_file=str(log_file),
                )
                rc = runner.run()

            self.assertEqual(rc, 1)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][-2:], ["run", "typecheck"])
            mock_node.assert_not_called()
            summary_txt = (root / "out.summary.log").read_text(encoding="utf-8")
            self.assertIn("vérification TypeScript (WebExt) : ko", summary_txt)
            self.assertIn("build TypeScript (WebExt) : non exécutés", summary_txt)
            self.assertIn("error TS2322", summary_txt)

    def test_build_ko_skips_node_tests_after_typecheck_ok(self) -> None:
        """Un échec build après typecheck ok bloque les tests Node."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._create_ts_project(root, has_typecheck=True)
            log_file = root / "build_ko.log"
            calls: list[list[str]] = []

            def fake_subproc(
                cmd: list[str], **_kw: object
            ) -> subprocess.CompletedProcess[str]:
                calls.append(cmd)
                code = 0 if cmd[-1] == "typecheck" else 1
                err = "" if code == 0 else "Build failed: syntax error in bundle"
                return subprocess.CompletedProcess(cmd, code, stdout="", stderr=err)

            with (
                patch(
                    "tests_runner.ts_builder.subprocess.run", side_effect=fake_subproc
                ),
                patch("tests_runner.stage_tracker.run_node_tests") as mock_node,
            ):
                runner = ClipboardTestRunner(
                    str(root),
                    use_clipboard=False,
                    no_format=True,
                    console_log_file=str(log_file),
                )
                rc = runner.run()

            self.assertEqual(rc, 1)
            self.assertEqual([c[-1] for c in calls], ["typecheck", "build"])
            mock_node.assert_not_called()
            summary_txt = (root / "build_ko.summary.log").read_text(encoding="utf-8")
            self.assertIn("build TypeScript (WebExt) : ko", summary_txt)

    def test_hybrid_python_ts_node_end_to_end_and_multiline_toml(self) -> None:
        """Valide le parseur TOML multi-lignes et le cycle hybride complet."""
        multiline = (
            "[tool.tests-runner]\n"
            "source_dirs = [\n"
            '    "PyMod",\n'
            '    "WebExt",\n'
            "]\n"
            'suites = ["PyMod", "WebExt"]\n'
        )
        parsed = _parse_simple_toml(multiline)
        self.assertEqual(parsed["source_dirs"], ["PyMod", "WebExt"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._create_ts_project(root, has_typecheck=True)
            py_mod = root / "PyMod"
            py_tests = py_mod / "tests"
            py_tests.mkdir(parents=True)
            (py_mod / "calc.py").write_text(
                '# SPDX-License-Identifier: GPL-3.0-or-later\n"""Calc."""\n\n'
                'def add(a: int, b: int) -> int:\n    """Add."""\n    return a + b\n',
                encoding="utf-8",
            )
            (py_tests / "test_calc.py").write_text(
                '# SPDX-License-Identifier: GPL-3.0-or-later\n"""Test."""\n'
                "import unittest\nfrom PyMod.calc import add\n\n"
                "class TestCalc(unittest.TestCase):\n"
                '    """Suite."""\n'
                "    def test_add(self) -> None:\n"
                '        """Vérifie add."""\n'
                "        self.assertEqual(add(2, 3), 5)\n",
                encoding="utf-8",
            )
            (root / "pyproject.toml").write_text(multiline, encoding="utf-8")
            log_file = root / "hybrid.log"

            def fake_npm(
                cmd: list[str], **_kw: object
            ) -> subprocess.CompletedProcess[str]:
                return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

            with patch("tests_runner.ts_builder.subprocess.run", side_effect=fake_npm):
                rc = ClipboardTestRunner(
                    str(root),
                    use_clipboard=False,
                    no_format=True,
                    console_log_file=str(log_file),
                ).run()

            self.assertEqual(rc, 0)
            summary_txt = (root / "hybrid.summary.log").read_text(encoding="utf-8")
            self.assertIn("tests python (PyMod) : ok", summary_txt)
            self.assertIn("vérification TypeScript (WebExt) : ok", summary_txt)
            self.assertIn("build TypeScript (WebExt) : ok", summary_txt)
            self.assertIn("tests node (WebExt) : ok", summary_txt)
