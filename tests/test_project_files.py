# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires pour project_files (exclusion unifiée et binaires venv)."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tests_runner.audit_runner import run_project_audits
from tests_runner.project_files import find_venv_binary, iter_project_files


class TestProjectFiles(unittest.TestCase):
    """Vérifie l'exploration unifiée des fichiers et la recherche d'outils."""

    def test_iter_project_files_respects_extra_excluded_and_tests_flag(self) -> None:
        """Ignore les dossiers standards, extra_excluded et tests selon le flag."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("x = 1\n", encoding="utf-8")
            (root / "archives").mkdir()
            (root / "archives" / "old.py").write_text("bad(\n", encoding="utf-8")
            (root / "tests").mkdir()
            (root / "tests" / "test_app.py").write_text("x = 1\n", encoding="utf-8")

            src_only = [
                rel
                for _, rel in iter_project_files(
                    tmp, {".py"}, extra_excluded=["archives"], include_tests=False
                )
            ]
            self.assertEqual(src_only, ["app.py"])

            with_tests = [
                rel
                for _, rel in iter_project_files(
                    tmp, {".py"}, extra_excluded=["archives"], include_tests=True
                )
            ]
            self.assertEqual(with_tests, ["app.py", "tests/test_app.py"])

    def test_audit_ignores_extra_excluded_dirs(self) -> None:
        """run_project_audits applique extra_excluded_dirs aux règles et tailles."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src" / "clean.py").write_text(
                '# SPDX-License-Identifier: GPL-3.0-or-later\n"""Ok."""\n',
                encoding="utf-8",
            )
            legacy = root / "src" / "legacy_dump"
            legacy.mkdir()
            (legacy / "no_spdx.py").write_text("x = 1\n" * 270, encoding="utf-8")

            errs, warns, _ = run_project_audits(
                tmp, {"extra_excluded_dirs": ["legacy_dump"]}, auto_fix=False
            )
            self.assertEqual((errs, warns), ([], []))

    def test_find_venv_binary_resolves_local_and_parent_venv(self) -> None:
        """Localise un outil dans .venv local ou parent avant le PATH."""
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            project = workspace / "subproj"
            project.mkdir()
            sub_dir = "Scripts" if os.name == "nt" else "bin"
            ext = ".exe" if os.name == "nt" else ""
            fake_tool = workspace / ".venv" / sub_dir / f"customtool{ext}"
            fake_tool.parent.mkdir(parents=True, exist_ok=True)
            fake_tool.write_text("", encoding="utf-8")

            with patch("tests_runner.project_files.shutil.which", return_value=None):
                found = find_venv_binary(("customtool",), search_root=project)
            self.assertEqual(found, ("customtool", str(fake_tool)))


if __name__ == "__main__":
    unittest.main()
