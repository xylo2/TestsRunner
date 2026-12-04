# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires de la fusion de couverture entre workers core et gui."""

import os
from pathlib import Path
import tempfile
import unittest

from tests_runner.runner import ClipboardTestRunner


class TestParallelCoverageCombine(unittest.TestCase):
    """Vérifie l'agrégation de couverture entre lots core et gui isolés."""

    def test_parallel_core_and_gui_batches_combine_coverage(self) -> None:
        """Fusionne les lignes exécutées par un test core et un test gui."""
        with tempfile.TemporaryDirectory() as tmp:
            src_dir = Path(tmp, "src")
            tests_dir = Path(tmp, "tests")
            src_dir.mkdir(parents=True)
            tests_dir.mkdir(parents=True)
            (src_dir / "widget_logic.py").write_text(
                '# SPDX-License-Identifier: GPL-3.0-or-later\n'
                '"""Module dual core/gui."""\n\n'
                'def core_part() -> int:\n'
                '    """Branche core."""\n'
                '    return 1\n\n'
                'def gui_part() -> int:\n'
                '    """Branche gui."""\n'
                '    return 2\n',
                encoding="utf-8",
            )
            (tests_dir / "test_core_only.py").write_text(
                'import unittest\nfrom widget_logic import core_part\n'
                'class TC(unittest.TestCase):\n'
                '    def test_c(self): self.assertEqual(core_part(), 1)\n',
                encoding="utf-8",
            )
            (tests_dir / "test_gui_only.py").write_text(
                'import sys, types, unittest\n'
                'sys.modules.setdefault("tkinter", types.ModuleType("tkinter"))\n'
                'import tkinter  # noqa: F401\n'
                'from widget_logic import gui_part\n'
                'class TG(unittest.TestCase):\n'
                '    def test_g(self): self.assertEqual(gui_part(), 2)\n',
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


if __name__ == "__main__":
    unittest.main()
