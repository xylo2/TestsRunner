# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires des règles qualité différenciées par type de fichier."""

from pathlib import Path
import tempfile
import unittest

from tests_runner import measure_file_effective_lines
from tests_runner.audit_runner import run_project_audits
from tests_runner.code_rules import check_directory_rules
from tests_runner.code_size_checker import check_directory_sizes


class TestFileTypeRules(unittest.TestCase):
    """Vérifie les règles .html, .css, .js et le décompte effectif."""

    def test_html_has_no_max_lines_and_blocks_backticks_only(self) -> None:
        """Autorise un .html long sans SPDX mais bloque les 3 backticks."""
        ticks: str = chr(96) * 3
        with tempfile.TemporaryDirectory() as tmp:
            clean_html: Path = Path(tmp, "page.html")
            clean_html.write_text("<div>ok</div>\n" * 300, encoding="utf-8")
            bad_html: Path = Path(tmp, "broken.html")
            bad_html.write_text(f"<p>{ticks}</p>\n", encoding="utf-8")
            f_errs, f_warns, fn_errs = check_directory_sizes(tmp)
            self.assertEqual((f_errs, f_warns, fn_errs), ([], [], []))
            rules: list[str] = check_directory_rules(tmp, require_spdx=True)
            self.assertEqual(len(rules), 1)
            self.assertIn("broken.html", rules[0])

    def test_css_blocks_backticks_without_requiring_spdx(self) -> None:
        """N'exige pas SPDX sur .css mais bloque les 3 backticks."""
        ticks: str = chr(96) * 3
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "ok.css").write_text("body { color: red; }\n", encoding="utf-8")
            Path(tmp, "ko.css").write_text(f"/* {ticks} */\n", encoding="utf-8")
            rules: list[str] = check_directory_rules(tmp, require_spdx=True)
            self.assertEqual(len(rules), 1)
            self.assertIn("ko.css", rules[0])

    def test_js_requires_comments_compact_check_and_autofix(self) -> None:
        """Vérifie commentaires JS, compacité stricte et auto_fix."""
        with tempfile.TemporaryDirectory() as tmp:
            target: Path = Path(tmp, "sample.js")
            target.write_text(
                "function compute(x) {\n  return x + 1;\n}\n",
                encoding="utf-8",
            )
            before: list[str] = check_directory_rules(tmp, require_spdx=True)
            self.assertEqual(len(before), 2)
            after: list[str] = check_directory_rules(
                tmp, require_spdx=True, auto_fix=True
            )
            self.assertEqual(after, [])
            fixed: str = target.read_text(encoding="utf-8")
            self.assertIn("// SPDX-License-Identifier: GPL-3.0-or-later", fixed)
            self.assertIn("// Fonction compute.", fixed)
            target.write_text(fixed + "const a = 1; const b = 2;\n", encoding="utf-8")
            compact: list[str] = check_directory_rules(tmp, require_spdx=True)
            self.assertEqual(len(compact), 1)
            self.assertIn("compactée", compact[0])

    def test_js_function_span_ignores_braces_in_strings_and_comments(self) -> None:
        """Ignore les accolades dans chaînes/commentaires et détecte export."""
        with tempfile.TemporaryDirectory() as tmp:
            js_src: str = (
                "// SPDX-License-Identifier: GPL-3.0-or-later\n"
                "// Fonction shortWithBraces.\n"
                "function shortWithBraces() {\n"
                '  const tpl = "{{{";\n'
                "  // accolade commentaire {\n"
                "  return tpl;\n"
                "}\n"
                "// Fonction exportedLong.\n"
                "export async function exportedLong() {\n"
                + ("  const step = 1;\n" * 6)
                + "}\n"
            )
            Path(tmp, "braces.js").write_text(js_src, encoding="utf-8")
            _, f_warns, fn_errs = check_directory_sizes(
                tmp, warn_func_lines=5, max_func_lines=6
            )
            self.assertEqual(f_warns, [])
            self.assertEqual(len(fn_errs), 1)
            self.assertIn("braces.js::exportedLong", fn_errs[0])

    def test_effective_line_count_ignores_comments_docstrings_and_blanks(self) -> None:
        """Exclut commentaires, docstrings et lignes vides des seuils de taille."""
        with tempfile.TemporaryDirectory() as tmp:
            py_code: str = (
                '"""Docstring module sur plusieurs lignes.\n'
                "Deuxieme ligne.\n"
                '"""\n\n'
                "# Commentaire explicatif\n"
                "def sample() -> int:\n"
                '    """Docstring fonction.\n'
                "    Detail.\n"
                '    """\n'
                "    # Commentaire interne\n\n"
                "    x: int = 1\n"
                "    return x\n"
            )
            Path(tmp, "mod.py").write_text(py_code, encoding="utf-8")
            js_code: str = (
                "/* Bloc commentaire\n   multiligne */\n\n"
                "// Commentaire simple\n"
                "function demo() {\n"
                "  // Ligne ignoree\n\n"
                "  return 1;\n"
                "}\n"
            )
            Path(tmp, "mod.js").write_text(js_code, encoding="utf-8")
            f_errs, f_warns, fn_errs = check_directory_sizes(
                tmp,
                max_file_lines=4,
                warn_func_lines=3,
                max_func_lines=3,
                warn_file_lines=4,
            )
            self.assertEqual((f_errs, f_warns, fn_errs), ([], [], []))

    def test_e2e_file_and_function_size_thresholds(self) -> None:
        """Applique 300/400 lignes sur run_e2e_chromium.py et tests/e2e/."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "tests" / "e2e").mkdir(parents=True)
            (root / "run_e2e_chromium.py").write_text("x = 1\n" * 310, encoding="utf-8")
            (root / "tests" / "e2e" / "e2e_flow.py").write_text(
                "y = 2\n" * 405, encoding="utf-8"
            )
            errs, warns, _ = run_project_audits(
                tmp,
                {"require_spdx": False, "audit_test_quality": False},
                auto_fix=False,
            )
            self.assertTrue(any("e2e_flow.py: 405 lignes > 400" in e for e in errs))
            self.assertTrue(
                any("run_e2e_chromium.py: 310 lignes >= 300" in w for w in warns)
            )

    def test_unit_test_file_and_function_size_thresholds(self) -> None:
        """Applique 350/450l par fichier et 60/90l par fonction/test(...) en tests."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "tests").mkdir()
            long_py_fn: str = "def test_big():\n" + ("    x = 1\n" * 92)
            (root / "tests" / "test_huge.py").write_text(
                long_py_fn + ("y = 2\n" * 365), encoding="utf-8"
            )
            long_js_cb: str = (
                'test("long callback", () => {\n' + ("  const a = 1;\n" * 62) + "});\n"
            )
            (root / "tests" / "sample.test.js").write_text(
                long_js_cb + ("const b = 2;\n" * 295), encoding="utf-8"
            )
            errs, warns, _ = run_project_audits(
                tmp,
                {"require_spdx": False, "audit_test_quality": False},
                auto_fix=False,
            )
            self.assertTrue(any("test_huge.py: 458 lignes > 450" in e for e in errs))
            self.assertTrue(
                any("test_huge.py::test_big" in e and "> 90" in e for e in errs)
            )
            self.assertTrue(
                any("sample.test.js: 359 lignes >= 350" in w for w in warns)
            )
            self.assertTrue(
                any("sample.test.js::long callback" in w and "> 60" in w for w in warns)
            )

    def test_measure_file_effective_lines_public_api(self) -> None:
        """Vérifie le décompte effectif et les seuils par catégorie via l'API publique."""
        py_src: str = '# commentaire\n"""doc"""\n\nx = 1\ny = 2\n'
        self.assertEqual(
            measure_file_effective_lines("src/app.py", py_src), (2, 210, 250)
        )
        self.assertEqual(
            measure_file_effective_lines("tests/test_app.py", py_src), (2, 350, 450)
        )
        self.assertEqual(
            measure_file_effective_lines("tests/e2e/flow.py", py_src), (2, 300, 400)
        )
        self.assertEqual(
            measure_file_effective_lines(
                "ui/styles.css", "/* c */\nbody { color: red; }\n"
            ),
            (1, 300, 350),
        )
        self.assertIsNone(measure_file_effective_lines("index.html", "<div>ok</div>\n"))


if __name__ == "__main__":
    unittest.main()
