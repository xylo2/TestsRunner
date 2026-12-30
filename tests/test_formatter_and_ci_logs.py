# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires pour code_formatter (--no-format) et github_ci_logs."""

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from tests_runner.code_formatter import format_python_dirs
from tests_runner.github_ci_logs import (
    extract_ci_error_lines,
    fetch_latest_failed_ci_logs,
    resolve_github_repo,
)
from tests_runner.runner import ClipboardTestRunner, run_cli


class TestFormatterAndCiLogs(unittest.TestCase):
    """Vérifie le formatage ruff/black et l'extraction des logs CI KO."""

    def _install_fake_tool(self, root: Path, tool_name: str) -> Path:
        """Installe un faux exécutable dans .venv du projet temporaire."""
        venv_bin: Path = root / ".venv" / ("Scripts" if os.name == "nt" else "bin")
        venv_bin.mkdir(parents=True, exist_ok=True)
        suffix: str = ".exe" if os.name == "nt" else ""
        tool_path: Path = venv_bin / f"{tool_name}{suffix}"
        tool_path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        tool_path.chmod(tool_path.stat().st_mode | stat.S_IEXEC)
        return tool_path

    def _seed_minimal_project(self, root: Path) -> Path:
        """Crée un package source et un test unitaire valide dans root."""
        src_dir = root / "src"
        src_dir.mkdir(exist_ok=True)
        (src_dir / "__init__.py").write_text(
            '# SPDX-License-Identifier: GPL-3.0-or-later\n"""Pkg."""\n',
            encoding="utf-8",
        )
        (src_dir / "math_ops.py").write_text(
            '# SPDX-License-Identifier: GPL-3.0-or-later\n"""Ops."""\n\n'
            'def double(val: int) -> int:\n    """Double."""\n    return val * 2\n',
            encoding="utf-8",
        )
        tests_dir = root / "tests"
        tests_dir.mkdir(exist_ok=True)
        (tests_dir / "test_ok.py").write_text(
            '# SPDX-License-Identifier: GPL-3.0-or-later\n"""Test."""\n'
            "import unittest\nfrom math_ops import double\n\n"
            'class T(unittest.TestCase):\n    """Suite."""\n'
            '    def test_one(self) -> None:\n        """Ok."""\n'
            "        self.assertEqual(double(3), 6)\n",
            encoding="utf-8",
        )
        return src_dir

    def test_format_python_dirs_and_no_format_flag(self) -> None:
        """Exécute ruff format par défaut et l'ignore avec --no-format."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._install_fake_tool(root, "ruff")
            src_dir = self._seed_minimal_project(root)
            calls: list[list[str]] = []

            def fake_subproc(
                cmd: list[str], **_kw: object
            ) -> subprocess.CompletedProcess[str]:
                calls.append(cmd)
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            with patch(
                "tests_runner.code_formatter.subprocess.run", side_effect=fake_subproc
            ):
                used = format_python_dirs([str(src_dir)], str(root))
                self.assertEqual(used, "ruff")
                self.assertEqual(len(calls), 1)
                self.assertIn("--line-length", calls[0])
                calls.clear()
                rc_no_fmt = ClipboardTestRunner(
                    str(root), use_clipboard=False, no_format=True
                ).run()
                self.assertEqual(rc_no_fmt, 0)
                self.assertEqual(calls, [])

    def test_black_fallback_and_pyproject_auto_format_false(self) -> None:
        """Utilise black si ruff est absent et respecte auto_format = false."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_py = self._install_fake_tool(root, "python")
            self._install_fake_tool(root, "black")
            src_dir = self._seed_minimal_project(root)
            (root / "pyproject.toml").write_text(
                "[tool.tests-runner]\nauto_format = false\n",
                encoding="utf-8",
            )
            calls: list[list[str]] = []

            def fake_subproc(
                cmd: list[str], **_kw: object
            ) -> subprocess.CompletedProcess[str]:
                calls.append(cmd)
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            with (
                patch("tests_runner.code_formatter.shutil.which", return_value=None),
                patch(
                    "tests_runner.code_formatter.subprocess.run",
                    side_effect=fake_subproc,
                ),
            ):
                with patch("tests_runner.project_files.sys.executable", str(fake_py)):
                    used = format_python_dirs([str(src_dir)], str(root))
                self.assertEqual(used, "black")
                self.assertNotIn("format", calls[0])
                calls.clear()
                rc = ClipboardTestRunner(str(root), use_clipboard=False).run()
                self.assertEqual(rc, 0)
                self.assertEqual(calls, [])

    def test_resolve_github_repo_from_ssh_and_https_remotes(self) -> None:
        """Déduit owner/repo depuis origin SSH ou HTTPS et gère l'absence."""
        with tempfile.TemporaryDirectory() as tmp:
            with patch(
                "tests_runner.github_ci_logs.subprocess.run",
                return_value=subprocess.CompletedProcess(
                    [], 0, stdout="git@github.com:xylo2/TestsRunner.git\n", stderr=""
                ),
            ):
                self.assertEqual(resolve_github_repo(tmp), "xylo2/TestsRunner")
            with patch(
                "tests_runner.github_ci_logs.subprocess.run",
                return_value=subprocess.CompletedProcess(
                    [], 128, stdout="", stderr="not a git repo"
                ),
            ):
                self.assertIsNone(resolve_github_repo(tmp))

    def test_fetch_latest_failed_ci_logs_extracts_errors(self) -> None:
        """Télécharge le ZIP du run KO et extrait les lignes d'erreur."""
        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w") as zf:
            zf.writestr(
                "1_test.txt",
                "Step 1 ok\nFAIL: test_login (tests.test_auth.TestAuth)\n"
                "AssertionError: 401 != 200\n",
            )
        zip_bytes: bytes = zip_buf.getvalue()
        runs_json = json.dumps(
            {
                "workflow_runs": [
                    {
                        "id": 999,
                        "name": "CI",
                        "head_branch": "main",
                        "html_url": "https://github.com",
                    }
                ]
            }
        ).encode("utf-8")

        def fake_get(url: str, _token: object) -> bytes:
            return zip_bytes if url.endswith("/logs") else runs_json

        extracted = extract_ci_error_lines(
            "ok\n##[error]Process completed with exit code 1."
        )
        self.assertTrue(any("##[error]" in line for line in extracted))
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch(
                "tests_runner.github_ci_logs._github_get_bytes", side_effect=fake_get
            ),
        ):
            rc, report = fetch_latest_failed_ci_logs(
                tmp, repo="xylo2/Demo", token="ghp_test"
            )
            self.assertEqual(rc, 1)
            self.assertIn("CI KO : CI (run #999, branche main)", report)
            self.assertIn("AssertionError: 401 != 200", report)

    def test_run_cli_ci_logs_mode(self) -> None:
        """Vérifie le point d'entrée CLI --ci-logs --no-clipboard."""
        buf = io.StringIO()
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch(
                "tests_runner.runner.fetch_latest_failed_ci_logs",
                return_value=(0, "Aucun workflow GitHub Actions en échec."),
            ),
            redirect_stdout(buf),
        ):
            rc = run_cli(tmp, ["--ci-logs", "--no-clipboard"])
        self.assertEqual(rc, 0)
        self.assertIn("Aucun workflow GitHub Actions en échec.", buf.getvalue())
