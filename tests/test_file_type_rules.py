# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires des règles qualité différenciées par type de fichier."""

from pathlib import Path
import tempfile
import unittest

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
            target.write_text(
                fixed + "const a = 1; const b = 2;\n", encoding="utf-8"
            )
            compact: list[str] = check_directory_rules(tmp, require_spdx=True)
            self.assertEqual(len(compact), 1)
            self.assertIn("compactée", compact[0])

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
                tmp, max_file_lines=4, warn_func_lines=3,
                max_func_lines=3, warn_file_lines=4,
            )
            self.assertEqual((f_errs, f_warns, fn_errs), ([], [], []))


if __name__ == "__main__":
    unittest.main()
