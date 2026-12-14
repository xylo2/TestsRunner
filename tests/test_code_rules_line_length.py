# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires pour la limite de 88 caractères par ligne en Python."""

import os
import tempfile
import unittest
from tests_runner.code_rules import SPDX_LINE, COPYRIGHT_LINE, check_directory_rules


class TestCodeRulesLineLength(unittest.TestCase):
    """Vérifie le contrôle de longueur maximale des lignes Python."""

    def test_rejects_python_line_exceeding_88_chars(self) -> None:
        """Signale une violation dès qu'une ligne Python atteint 89 caractères."""
        with tempfile.TemporaryDirectory() as tmp:
            py_path = os.path.join(tmp, "sample.py")
            long_val = "x" * 81
            content = (
                f"{SPDX_LINE}\n{COPYRIGHT_LINE}\n"
                '"""Docstring module."""\n'
                f'VAL = "{long_val}"\n'
            )
            with open(py_path, "w", encoding="utf-8") as f_out:
                f_out.write(content)
            violations = check_directory_rules(tmp, require_spdx=True)
            self.assertTrue(any("88 car." in v for v in violations))

    def test_accepts_python_line_at_88_chars(self) -> None:
        """Accepte une ligne Python de 88 caractères exactement."""
        with tempfile.TemporaryDirectory() as tmp:
            py_path = os.path.join(tmp, "ok_sample.py")
            exact_val = "x" * 80
            content = (
                f"{SPDX_LINE}\n{COPYRIGHT_LINE}\n"
                '"""Docstring module."""\n'
                f'VAL = "{exact_val}"\n'
            )
            with open(py_path, "w", encoding="utf-8") as f_out:
                f_out.write(content)
            violations = check_directory_rules(tmp, require_spdx=True)
            self.assertEqual(violations, [])
