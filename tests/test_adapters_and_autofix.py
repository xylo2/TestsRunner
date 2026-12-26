# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires pour function_test_adapter, node_coverage et auto_fix."""

import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
import warnings

from tests_runner.code_rules import check_directory_rules
from tests_runner.config_loader import parse_failed_tests_arg
from tests_runner.coverage_combiner import build_combined_coverage_report
from tests_runner.env_discovery import (
    copy_to_clipboard,
    discover_project_suites,
)
from tests_runner.function_test_adapter import (
    SimpleMonkeyPatch,
    discover_function_tests,
)
from tests_runner.node_coverage import parse_v8_coverage_dir
from tests_runner.suite_helpers import (
    _format_suite_diagnostics,
    find_node_binary,
)


class TestAdaptersAndAutoFix(unittest.TestCase):
    """Vérifie SimpleMonkeyPatch, fixtures pytest, V8 et auto_fix."""

    def test_simple_monkeypatch_env_and_attr(self) -> None:
        """Vérifie setenv, delenv, setattr et la restauration undo."""
        mp = SimpleMonkeyPatch()
        os.environ["TR_TEMP_VAR"] = "initial"
        mp.setenv("TR_TEMP_VAR", "override")
        mp.setenv("TR_NEW_VAR", "created")
        self.assertEqual(os.environ["TR_TEMP_VAR"], "override")
        self.assertEqual(os.environ["TR_NEW_VAR"], "created")
        mp.delenv("TR_TEMP_VAR")
        self.assertNotIn("TR_TEMP_VAR", os.environ)
        with self.assertRaises(KeyError):
            mp.delenv("TR_MISSING_KEY", raising=True)
        mp.delenv("TR_MISSING_KEY", raising=False)

        class Dummy:
            """Classe factice."""

            val: int = 1

        obj = Dummy()
        mp.setattr(obj, "val", 99)
        mp.setattr(obj, "extra", "ok")
        self.assertEqual(obj.val, 99)
        self.assertEqual(obj.extra, "ok")
        mp.undo()
        self.assertEqual(os.environ["TR_TEMP_VAR"], "initial")
        self.assertNotIn("TR_NEW_VAR", os.environ)
        self.assertEqual(obj.val, 1)
        self.assertFalse(hasattr(obj, "extra"))
        os.environ.pop("TR_TEMP_VAR", None)
    def test_discover_function_tests_sync_async_and_fixtures(self) -> None:
        """Exécute des fonctions test_* sync/async avec conftest et tmp_path."""
        with tempfile.TemporaryDirectory() as tmp:
            pkg_dir = Path(tmp, "subpkg")
            tests_dir = pkg_dir / "tests"
            tests_dir.mkdir(parents=True)
            (pkg_dir / "__init__.py").write_text("", encoding="utf-8")
            (tests_dir / "__init__.py").write_text("", encoding="utf-8")
            (tests_dir / "conftest.py").write_text(
                "def temp_sample():\n"
                "    return 'fixture_ok'\n",
                encoding="utf-8",
            )
            (tests_dir / "test_fn_demo.py").write_text(
                "import asyncio\n\n"
                "def test_sync_with_fixtures(tmp_path, monkeypatch, temp_sample):\n"
                "    monkeypatch.setenv('TR_FN_FLAG', '1')\n"
                "    f = tmp_path / 'out.txt'\n"
                "    f.write_text(temp_sample, encoding='utf-8')\n"
                "    assert f.read_text(encoding='utf-8') == 'fixture_ok'\n\n"
                "async def test_async_fn():\n"
                "    await asyncio.sleep(0)\n"
                "    assert 2 + 2 == 4\n",
                encoding="utf-8",
            )
            sys.path.insert(0, tmp)
            try:
                suite = discover_function_tests(str(tests_dir), tmp)
                self.assertEqual(suite.countTestCases(), 2)
                res = unittest.TestResult()
                suite.run(res)
                self.assertEqual(res.testsRun, 2)
                self.assertEqual(len(res.failures) + len(res.errors), 0)
            finally:
                if tmp in sys.path:
                    sys.path.remove(tmp)
                for mod_name in list(sys.modules):
                    if mod_name == "subpkg" or mod_name.startswith("subpkg."):
                        sys.modules.pop(mod_name, None)

    def test_code_rules_auto_fix_inserts_spdx_and_docstrings(self) -> None:
        """Vérifie l'insertion automatique SPDX et docstrings via auto_fix."""
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp, "mod_no_doc.py")
            target.write_text(
                "class Box:\n"
                "    def compute(self, x):\n"
                "        return x * 2\n",
                encoding="utf-8",
            )
            violations = check_directory_rules(tmp, require_spdx=True, auto_fix=True)
            self.assertEqual(violations, [])
            fixed_txt = target.read_text(encoding="utf-8")
            self.assertIn("SPDX-License-Identifier: GPL-3.0-or-later", fixed_txt)
            self.assertIn('"""Module mod_no_doc.py."""', fixed_txt)
            self.assertIn('"""Classe Box."""', fixed_txt)
            self.assertIn('"""Fonction compute."""', fixed_txt)
    def test_parse_v8_coverage_and_combined_report(self) -> None:
        """Vérifie le calcul de couverture V8 Node.js et la fusion."""
        with tempfile.TemporaryDirectory() as tmp:
            sub_dir = Path(tmp, "dir+1 space")
            sub_dir.mkdir(parents=True)
            js_file = sub_dir / "app.js"
            js_src = (
                "// commentaire\n"
                "function used() {\n"
                "  return 1;\n"
                "}\n"
                "function unused() {\n"
                "  return 2;\n"
                "}\n"
            )
            js_file.write_text(js_src, encoding="utf-8")
            unused_off = js_src.index("function unused")
            v8_dir = Path(tmp, "v8_cov")
            v8_dir.mkdir(parents=True)
            encoded_url = js_file.as_uri().replace("+", "%2B")
            payload = {
                "result": [
                    {
                        "url": encoded_url,
                        "functions": [
                            {
                                "ranges": [
                                    {
                                        "startOffset": unused_off,
                                        "endOffset": len(js_src),
                                        "count": 0,
                                    }
                                ]
                            }
                        ],
                    }
                ]
            }
            (v8_dir / "cov_0.json").write_text(
                json.dumps(payload), encoding="utf-8"
            )
            rows, tot_exec, tot_hit = parse_v8_coverage_dir(str(v8_dir), tmp)
            self.assertEqual(len(rows), 1)
            self.assertEqual((tot_exec, tot_hit), (4, 2))
            cov_out = os.path.join(tmp, "combined.txt")
            rate = build_combined_coverage_report(
                [], tmp, None, str(v8_dir), cov_out
            )
            self.assertEqual(rate, 50.0)
            cov_txt = Path(cov_out).read_text(encoding="utf-8")
            self.assertIn("Couverture Node.js (V8)", cov_txt)
    def test_helpers_clipboard_tokens_and_discovery(self) -> None:
        """Vérifie copy_to_clipboard, tokens JSON, node et discovery."""
        copied_buf: list[str] = []
        fake_tk = types.ModuleType("tkinter")

        class FakeRoot:
            """Fenêtre Tk simulée."""

            def withdraw(self) -> None:
                """Masque."""

            def clipboard_clear(self) -> None:
                """Vide."""

            def clipboard_append(self, txt: str) -> None:
                """Ajoute."""
                copied_buf.append(txt)

            def update(self) -> None:
                """Rafraîchit."""

            def destroy(self) -> None:
                """Détruit."""

        fake_tk.Tk = FakeRoot  # type: ignore[attr-defined]
        prev_tk = sys.modules.get("tkinter")
        sys.modules["tkinter"] = fake_tk
        try:
            copy_to_clipboard("diag_clip")
        finally:
            if prev_tk is None:
                sys.modules.pop("tkinter", None)
            else:
                sys.modules["tkinter"] = prev_tk
        self.assertEqual(copied_buf, ["diag_clip"])

        json_arg = json.dumps(["test_x (pkg.ModCase)", "pkg.ModCase.test_y"])
        self.assertEqual(
            parse_failed_tests_arg(json_arg),
            ["pkg.ModCase.test_x", "pkg.ModCase.test_y"],
        )
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = "Scripts" if os.name == "nt" else "bin"
            bin_name = "node.exe" if os.name == "nt" else "node"
            fake_node = Path(tmp, ".venv", bin_dir, bin_name)
            fake_node.parent.mkdir(parents=True, exist_ok=True)
            fake_node.write_text("", encoding="utf-8")
            self.assertEqual(find_node_binary(Path(tmp)), str(fake_node))
            sub_tests = Path(tmp, "module_a", "tests")
            sub_tests.mkdir(parents=True)
            suites = discover_project_suites(tmp, {})
            self.assertEqual(len(suites), 1)
            self.assertEqual(suites[0][0], "module_a")
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            warnings.warn("test warn", UserWarning)
            diag = _format_suite_diagnostics("Suite", 3, 1, "FAIL detail", caught)
            self.assertIn("ÉCHECS Suite (1/3)", diag)
            self.assertIn("WARNINGS Suite (1)", diag)


if __name__ == "__main__":
    unittest.main()
