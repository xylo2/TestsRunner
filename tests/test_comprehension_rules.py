# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires des règles AST sur les compréhensions Python."""

from pathlib import Path
import tempfile
import unittest

from tests_runner.code_rules import check_directory_rules


def _audit_snippet(body: str) -> list[str]:
    """Écrit un module temporaire valide et retourne ses violations."""
    header: str = (
        "# SPDX-License-Identifier: GPL-3.0-or-later\n"
        "# Copyright (C) 2026 Utilisateur_A\n"
        '"""Module temporaire de test."""\n\n'
    )
    with tempfile.TemporaryDirectory() as tmp_dir:
        target: Path = Path(tmp_dir) / "sample.py"
        target.write_text(header + body + "\n", encoding="utf-8")
        return check_directory_rules(tmp_dir, require_spdx=True, auto_fix=False)


class TestComprehensionRules(unittest.TestCase):
    """Vérifie le blocage AST des compréhensions non conformes."""

    def test_valid_simple_comprehensions_pass(self) -> None:
        """Accepte les compréhensions courtes à un générateur et un filtre."""
        code: str = (
            "a = [x for x in items if x > 0]\n"
            "b = {x for x in items if x > 0}\n"
            "c = {x: x for x in items if x > 0}\n"
            "d = sum(x for x in items if x > 0)\n"
        )
        self.assertEqual(_audit_snippet(code), [])

    def test_blocks_over_88_chars_single_line(self) -> None:
        """Bloque une compréhension dépassant 88 caractères sur une ligne."""
        long_var: str = "very_long_source_collection_name_" * 2
        line: str = f"vals = [item for item in {long_var}]\n"
        self.assertGreater(len(line.strip()), 88)
        issues: list[str] = _audit_snippet(line)
        self.assertEqual(len(issues), 1)
        self.assertIn("> 88 car.", issues[0])

    def test_blocks_over_88_chars_multiline_span(self) -> None:
        """Bloque une compréhension multi-lignes avec une ligne > 88 car."""
        long_name: str = "x" * 82
        code: str = (
            "vals = [\n"
            f"    item for item in {long_name}\n"
            "]\n"
        )
        issues: list[str] = _audit_snippet(code)
        self.assertEqual(len(issues), 1)
        self.assertIn("> 88 car.", issues[0])
    def test_blocks_exact_boundary_88_vs_89(self) -> None:
        """Autorise exactement 88 caractères et bloque à 89 caractères."""
        prefix: str = "res = [v for v in "
        pad_88: str = "a" * (88 - len(prefix) - 1)
        line_88: str = f"{prefix}{pad_88}]"
        line_89: str = f"{prefix}{pad_88}a]"
        self.assertEqual(len(line_88), 88)
        self.assertEqual(len(line_89), 89)
        self.assertEqual(_audit_snippet(line_88), [])
        self.assertEqual(len(_audit_snippet(line_89)), 1)

    def test_blocks_multiple_generators_all_types(self) -> None:
        """Bloque len(generators) > 1 sur List/Set/DictComp et GeneratorExp."""
        snippets = (
            "r = [x for row in grid for x in row]",
            "r = {x for row in grid for x in row}",
            "r = {x: x for row in grid for x in row}",
            "r = sum(x for row in grid for x in row)",
        )
        for snippet in snippets:
            issues: list[str] = _audit_snippet(snippet)
            self.assertEqual(len(issues), 1)
            self.assertIn("multi-générateurs", issues[0])

    def test_blocks_multiple_if_filters(self) -> None:
        """Bloque une compréhension cumulant plus d'une clause if."""
        code: str = "r = [x for x in items if x > 0 if x < 10]\n"
        issues: list[str] = _audit_snippet(code)
        self.assertEqual(len(issues), 1)
        self.assertIn("> 1 filtre if", issues[0])

    def test_blocks_nested_comprehension(self) -> None:
        """Bloque toute compréhension imbriquée dans une autre."""
        code: str = "r = [[x for x in row] for row in grid]\n"
        issues: list[str] = _audit_snippet(code)
        self.assertGreaterEqual(len(issues), 1)
        self.assertIn("imbriquée", issues[0])


if __name__ == "__main__":
    unittest.main()
