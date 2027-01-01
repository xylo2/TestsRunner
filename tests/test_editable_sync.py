# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires pour la synchronisation locale editable (-e) des dépôts frères."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tests_runner.editable_sync import (
    get_installed_editable_paths,
    is_ci_environment,
    parse_editable_dev_paths,
    sync_editable_dev_deps,
)


class TestEditableDevSync(unittest.TestCase):
    """Vérifie l'analyse de requirements-dev.txt et la liaison -e en local."""

    def test_is_ci_environment_and_parse_editable_dev_paths(self) -> None:
        """Détecte CI/GITHUB_ACTIONS et résout uniquement les frères locaux valides."""
        with patch.dict("os.environ", {"CI": "", "GITHUB_ACTIONS": ""}, clear=False):
            self.assertFalse(is_ci_environment())
        with patch.dict("os.environ", {"GITHUB_ACTIONS": "true"}, clear=False):
            self.assertTrue(is_ci_environment())

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            proj = ws / "MainApp"
            proj.mkdir()
            sib_a = ws / "SiblingA"
            sib_a.mkdir()
            (sib_a / "pyproject.toml").write_text("[project]\nname='a'\n", encoding="utf-8")
            sib_b = ws / "SiblingB"
            sib_b.mkdir()
            (sib_b / "setup.py").write_text("from setuptools import setup\n", encoding="utf-8")
            not_a_pkg = ws / "DocsOnly"
            not_a_pkg.mkdir()

            req_dev = proj / "requirements-dev.txt"
            req_dev.write_text(
                "-r requirements.txt\n"
                "# Commentaire\n"
                "-e ../SiblingA  # inline comment\n"
                "--editable ../SiblingB\n"
                "-e ../SiblingA\n"
                "-e ../MissingRepo\n"
                "-e ../DocsOnly\n",
                encoding="utf-8",
            )
            parsed = parse_editable_dev_paths(str(req_dev))
            self.assertEqual(
                parsed,
                [os.path.realpath(str(sib_a)), os.path.realpath(str(sib_b))],
            )
    def test_sync_editable_dev_deps_installs_only_missing_locally(self) -> None:
        """Lie uniquement les dépôts non encore éditables et reste inactif en CI."""
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            proj = ws / "MainApp"
            proj.mkdir()
            sib_ok = ws / "AlreadyEditable"
            sib_ok.mkdir()
            (sib_ok / "pyproject.toml").write_text("[project]\nname='ok'\n", encoding="utf-8")
            sib_need = ws / "FrozenCopy"
            sib_need.mkdir()
            (sib_need / "pyproject.toml").write_text("[project]\nname='need'\n", encoding="utf-8")
            (proj / "requirements-dev.txt").write_text(
                "-e ../AlreadyEditable\n-e ../FrozenCopy\n",
                encoding="utf-8",
            )

            probe_payload = json.dumps([sib_ok.resolve().as_uri()])
            pip_calls: list[list[str]] = []

            def fake_subproc(
                cmd: list[str], **_kw: object
            ) -> subprocess.CompletedProcess[str]:
                if len(cmd) >= 2 and cmd[1] == "-c":
                    return subprocess.CompletedProcess(cmd, 0, stdout=probe_payload, stderr="")
                pip_calls.append(list(cmd))
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            with (
                patch.dict("os.environ", {"CI": "", "GITHUB_ACTIONS": ""}, clear=False),
                patch(
                    "tests_runner.editable_sync.subprocess.run", side_effect=fake_subproc
                ),
            ):
                detected = get_installed_editable_paths("python")
                self.assertIn(os.path.normcase(os.path.realpath(str(sib_ok))), detected)
                linked = sync_editable_dev_deps("python", str(proj))

            self.assertEqual(linked, [os.path.realpath(str(sib_need))])
            self.assertEqual(len(pip_calls), 1)
            self.assertEqual(
                pip_calls[0][-3:], ["--no-deps", "-e", os.path.realpath(str(sib_need))]
            )

            with (
                patch.dict("os.environ", {"CI": "true"}, clear=False),
                patch(
                    "tests_runner.editable_sync.subprocess.run", side_effect=fake_subproc
                ) as mock_ci,
            ):
                self.assertEqual(sync_editable_dev_deps("python", str(proj)), [])
                mock_ci.assert_not_called()


if __name__ == "__main__":
    unittest.main()
