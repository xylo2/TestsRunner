# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires principaux de la librairie tests_runner."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tests_runner.code_rules import check_directory_rules
from tests_runner.code_size_checker import check_directory_sizes
from tests_runner.config_loader import (
    _parse_simple_toml,
    load_project_config,
    parse_failed_tests_arg,
)
from tests_runner.env_discovery import resolve_venv_python
from tests_runner.runner import ClipboardTestRunner
from tests_runner.url_fixer import repair_project_urls


class TestTestsRunnerPackage(unittest.TestCase):
    """Vérifie les fonctionnalités principales de tests_runner."""

    def test_resolve_venv_python_bootstraps_when_missing(self) -> None:
        """Vérifie la création automatique du .venv et pip install -e ."""
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "pyproject.toml").write_text(
                "[project]\nname='x'\n", encoding="utf-8"
            )
            calls = []

            def fake_run(cmd, **kwargs):
                calls.append(cmd)
                if len(cmd) >= 4 and cmd[2] == "venv":
                    py_rel = (
                        Path("Scripts/python.exe")
                        if os.name == "nt"
                        else Path("bin/python")
                    )
                    py_full = Path(cmd[3]) / py_rel
                    py_full.parent.mkdir(parents=True, exist_ok=True)
                    py_full.write_text("", encoding="utf-8")
                return subprocess.CompletedProcess(cmd, 0)

            with patch(
                "tests_runner.env_discovery.subprocess.run", side_effect=fake_run
            ):
                venv_py = resolve_venv_python(tmp)
            self.assertIsNotNone(venv_py)
            self.assertTrue(any("venv" in c for c in calls))
            self.assertTrue(any("-e" in c and tmp in c for c in calls))
    def test_resolve_venv_skips_editable_without_project_section(self) -> None:
        """Vérifie qu'un pyproject.toml sans [project] évite UNKNOWN-0.0.0."""
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "pyproject.toml").write_text(
                "[tool.tests-runner]\n", encoding="utf-8"
            )
            calls = []

            def fake_run(cmd, **kwargs):
                calls.append(cmd)
                if len(cmd) >= 4 and cmd[2] == "venv":
                    py_rel = (
                        Path("Scripts/python.exe")
                        if os.name == "nt"
                        else Path("bin/python")
                    )
                    py_full = Path(cmd[3]) / py_rel
                    py_full.parent.mkdir(parents=True, exist_ok=True)
                    py_full.write_text("", encoding="utf-8")
                return subprocess.CompletedProcess(cmd, 0)

            with patch(
                "tests_runner.env_discovery.subprocess.run", side_effect=fake_run
            ):
                resolve_venv_python(tmp)
            self.assertFalse(any("-e" in c and tmp in c for c in calls))

    def test_parse_failed_tests_arg(self) -> None:
        """Vérifie le découpage d'identifiants par virgules ou espaces."""
        raw_val: str = "test_a, test_b test_c"
        self.assertEqual(
            parse_failed_tests_arg(raw_val),
            ["test_a", "test_b", "test_c"],
        )
        self.assertEqual(parse_failed_tests_arg(""), [])
    def test_repair_project_urls_svg_and_cleanup(self) -> None:
        """Vérifie la réparation des URLs, SVG, badges GitHub et purge."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "iaexport").write_text("temp", encoding="utf-8")
            (root / "custom.tmp").write_text("temp2", encoding="utf-8")
            svg_file = root / "icon.svg"
            bad_svg: str = "http" + ":w3.org/2000/svg"
            svg_file.write_text(
                f'<svg xmlns="{bad_svg}"></svg>\n', encoding="utf-8"
            )
            gh_base: str = "https://" + "github" + ".com"
            readme = root / "README.md"
            readme.write_text(
                f"[![CI]({gh_base})]({gh_base})\n"
                f"[TestsRunner]({gh_base})\n"
                f"[ci-badge]: {gh_base}\n"
                f"pip install git+{gh_base}\n",
                encoding="utf-8",
            )
            sample = root / "sample.py"
            dom_ex: str = "example" + ".com"
            dom_org: str = "example" + ".org"
            dom_ggl: str = "google" + ".com"
            dom_gh: str = "github" + ".com"
            dom_fr: str = "mon-domaine" + ".fr"
            lines_in = [
                f'A = "https:///{dom_ex}/a"',
                f'B = "https:{dom_org}/b"',
                f'C = "https://{dom_ggl}/search"',
                f'D = "https://www.{dom_gh}/user/repo"',
                f'E = "https://{dom_fr}/page"',
            ]
            sample.write_text("\n".join(lines_in) + "\n", encoding="utf-8")
            res = repair_project_urls(
                root,
                extra_artifacts=["custom.tmp"],
                extra_domains={dom_fr: "www." + dom_fr},
                repo_name="DemoRepo",
            )
            self.assertFalse((root / "iaexport").exists())
            self.assertFalse((root / "custom.tmp").exists())
            self.assertEqual(res.get("sample.py"), 1)
            self.assertEqual(res.get("icon.svg"), 1)
            self.assertEqual(res.get("README.md"), 1)
            svg_txt: str = svg_file.read_text(encoding="utf-8")
            self.assertIn("http://www." + "w3" + ".org/2000/svg", svg_txt)
            fixed: str = sample.read_text(encoding="utf-8")
            self.assertIn("https://" + "example" + ".com/a", fixed)
            self.assertIn("https://" + "example" + ".org/b", fixed)
            self.assertIn("https://www." + "google" + ".com/search", fixed)
            self.assertIn("https://" + "github" + ".com/user/repo", fixed)
            self.assertIn("https://www." + "mon-domaine" + ".fr/page", fixed)
            rd_txt: str = readme.read_text(encoding="utf-8")
            self.assertIn("/xylo2/DemoRepo/actions/workflows/ci.yml", rd_txt)
            self.assertIn("/xylo2/TestsRunner)", rd_txt)
    def test_code_rules_and_sizes(self) -> None:
        """Vérifie la détection SPDX, backticks et tailles JS/Python."""
        with tempfile.TemporaryDirectory() as tmp:
            bad_file = os.path.join(tmp, "bad.py")
            with open(bad_file, "w", encoding="utf-8") as f_out:
                f_out.write("x = 1\n" * 260)
            js_file = os.path.join(tmp, "app.js")
            ticks: str = chr(96) * 3
            js_body = (
                "function bigFunc() {\n"
                + ("  const a = 1;\n" * 52)
                + "}\n"
                + f"// {ticks}\n"
            )
            with open(js_file, "w", encoding="utf-8") as f_js:
                f_js.write(js_body)
            rules = check_directory_rules(tmp, require_spdx=True)
            file_errs, _, fn_errs = check_directory_sizes(
                tmp, max_file_lines=250, max_func_lines=50
            )
            self.assertTrue(any("SPDX" in r for r in rules))
            self.assertTrue(any("backticks" in r for r in rules))
            self.assertEqual(len(file_errs), 1)
            self.assertTrue(any("bigFunc" in e for e in fn_errs))

    def test_config_loader_and_simple_toml(self) -> None:
        """Vérifie le chargement pyproject.toml et le parseur simple."""
        sample_toml = (
            "[tool.tests-runner]\n"
            'suites = ["s1", "s2"]\n'
            "require_spdx = false\n"
            "max_file_lines = 180\n"
            'repo_name = "MonProjet"\n'
            "[tool.tests-runner.canonical_domains]\n"
            '"ex.fr" = "www.ex.fr"\n'
            "[tool.tests-runner.url_replacements]\n"
            '"old.ex" = "new.ex"\n'
        )
        parsed = _parse_simple_toml(
            sample_toml + "[tool.tests-runner]\nraw_bare = ValeurBrute\n"
        )
        self.assertEqual(parsed["suites"], ["s1", "s2"])
        self.assertFalse(parsed["require_spdx"])
        self.assertEqual(parsed["max_file_lines"], 180)
        self.assertEqual(parsed["raw_bare"], "ValeurBrute")
        doms = parsed["canonical_domains"]
        self.assertEqual(doms["ex.fr"], "www.ex.fr")
        self.assertEqual(parsed["url_replacements"]["old.ex"], "new.ex")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(load_project_config(tmp), {})
            toml_path = Path(tmp, "pyproject.toml")
            toml_path.write_text(sample_toml, encoding="utf-8")
            loaded = load_project_config(tmp)
            self.assertEqual(loaded["max_file_lines"], 180)
            self.assertEqual(loaded["repo_name"], "MonProjet")

    def test_audit_only_skip_audit_and_coverage_pct_file(self) -> None:
        """Vérifie les modes --audit-only, --skip-audit et --coverage-pct-file."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "iaexport").write_text("temp", encoding="utf-8")
            rc_audit_ko = ClipboardTestRunner(
                project_root=tmp, use_clipboard=False, audit_only=True
            ).run()
            self.assertEqual(rc_audit_ko, 1)
            self.assertTrue((root / "iaexport").exists())
            pct_out = root / "cov_pct.txt"
            rc_skip = ClipboardTestRunner(
                project_root=tmp,
                use_clipboard=False,
                skip_audit=True,
                coverage_pct_file=str(pct_out),
            ).run()
            self.assertEqual(rc_skip, 0)
            self.assertTrue(pct_out.read_text(encoding="utf-8").endswith("%"))

    def test_default_min_coverage_85_enforced_without_coverage_file(self) -> None:
        """Exige 85.0 % par défaut même sans --coverage-file ni --coverage-pct-file."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src_dir = root / "src"
            tests_dir = root / "tests"
            src_dir.mkdir(parents=True)
            tests_dir.mkdir(parents=True)
            (src_dir / "partial.py").write_text(
                '# SPDX-License-Identifier: GPL-3.0-or-later\n'
                '"""Module partiellement couvert."""\n\n'
                'def covered_fn() -> int:\n    """Branche 1."""\n    return 1\n\n'
                'def uncov_a() -> int:\n    """Branche 2."""\n    return 2\n\n'
                'def uncov_b() -> int:\n    """Branche 3."""\n    return 3\n',
                encoding="utf-8",
            )
            (tests_dir / "test_partial.py").write_text(
                '# SPDX-License-Identifier: GPL-3.0-or-later\n"""Test."""\n'
                "import unittest\nfrom partial import covered_fn\n\n"
                'class T(unittest.TestCase):\n    """Suite."""\n'
                '    def test_one(self) -> None:\n        """Ok."""\n'
                "        self.assertEqual(covered_fn(), 1)\n",
                encoding="utf-8",
            )
            rep_file = str(root / "report.txt")
            runner = ClipboardTestRunner(
                project_root=tmp, use_clipboard=False, report_file=rep_file
            )
            self.assertEqual(runner.min_coverage, 85.0)
            self.assertEqual(runner.run(), 1)
            self.assertIn(
                "85.0%", Path(rep_file).read_text(encoding="utf-8")
            )


if __name__ == "__main__":
    unittest.main()
