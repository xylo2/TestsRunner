# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests d'intégration des flux E2E réels, relance .venv et --audit-only."""

from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tests_runner.e2e_hooks import run_e2e_hook_command
from tests_runner.env_discovery import _install_venv_deps
from tests_runner.runner import ClipboardTestRunner, run_cli


def _seed_valid_repo(root: Path) -> None:
    """Crée un dépôt minimal valide (source + test unitaire)."""
    src_dir = root / "src"
    tests_dir = root / "tests"
    src_dir.mkdir(parents=True, exist_ok=True)
    tests_dir.mkdir(parents=True, exist_ok=True)
    (src_dir / "mod.py").write_text(
        '# SPDX-License-Identifier: GPL-3.0-or-later\n"""Mod."""\n\n'
        'def val() -> int:\n    """Retourne 1."""\n    return 1\n',
        encoding="utf-8",
    )
    (tests_dir / "test_mod.py").write_text(
        '# SPDX-License-Identifier: GPL-3.0-or-later\n"""Test."""\n'
        "import unittest\nfrom mod import val\n\n"
        'class T(unittest.TestCase):\n    """Suite."""\n'
        '    def test_v(self) -> None:\n        """Ok."""\n'
        "        self.assertEqual(val(), 1)\n",
        encoding="utf-8",
    )


class TestE2EAndCliFlows(unittest.TestCase):
    """Vérifie l'exécution E2E réelle, la relance .venv et les hooks."""

    def test_run_cli_e2e_strict_success_and_failure_in_summary_log(self) -> None:
        """Exécute tools/run_e2e_chromium.py en réel (succès puis échec loggé)."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_valid_repo(root)
            tools_dir = root / "tools"
            tools_dir.mkdir()
            e2e_script = tools_dir / "run_e2e_chromium.py"
            e2e_script.write_text(
                "import sys\n"
                "assert '--strict' in sys.argv\n"
                "print('[E2E] Scenario nominal OK', flush=True)\n",
                encoding="utf-8",
            )
            log_ok = root / "e2e_ok.log"
            buf_ok = io.StringIO()
            with redirect_stdout(buf_ok):
                rc_ok = run_cli(
                    tmp,
                    [
                        "--no-clipboard",
                        "--e2e-strict",
                        "--console-log-file",
                        str(log_ok),
                    ],
                )
            self.assertEqual(rc_ok, 0)
            self.assertIn(
                "tests e2e : ok",
                (root / "e2e_ok.summary.log").read_text(encoding="utf-8"),
            )

            e2e_script.write_text(
                "import sys\n"
                "print('=== DIAGNOSTIC E2E DÉTAILLÉ ===', flush=True)\n"
                "print('[Stacktrace]\\nAssertionError: E2E KO', flush=True)\n"
                "sys.exit(1)\n",
                encoding="utf-8",
            )
            log_ko = root / "e2e_ko.log"
            buf_ko = io.StringIO()
            with redirect_stdout(buf_ko):
                rc_ko = run_cli(
                    tmp,
                    ["--no-clipboard", "--e2e", "--console-log-file", str(log_ko)],
                )
            self.assertEqual(rc_ko, 1)
            sum_ko = (root / "e2e_ko.summary.log").read_text(encoding="utf-8")
            self.assertIn("tests e2e : ko", sum_ko)
            self.assertIn("AssertionError: E2E KO", sum_ko)

    def test_e2e_hook_missing_script_strict_vs_permissive(self) -> None:
        """Signale un hook E2E manquant uniquement en mode strict."""
        with tempfile.TemporaryDirectory() as tmp:
            failed: list[str] = []
            res_perm = run_e2e_hook_command(
                tmp, "SuiteA", "absent_e2e.py", strict=False
            )
            self.assertEqual(res_perm, (0, 0, ""))
            cnt, fail, diag = run_e2e_hook_command(
                tmp, "SuiteA", "absent_e2e.py", strict=True, failed_collector=failed
            )
            self.assertEqual((cnt, fail), (1, 1))
            self.assertIn("[E2E:SuiteA] absent_e2e.py", failed)
            self.assertIn("Script E2E introuvable", diag)

    def test_run_cli_relaunches_into_discovered_venv_and_installs_deps(self) -> None:
        """Relance dans .venv en filtrant --console-log-file et installe requirements."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".venv").mkdir()
            (root / "pyproject.toml").write_text(
                "[project]\nname = 'demo'\n[project.optional-dependencies]\ndev = ['ruff']\n",
                encoding="utf-8",
            )
            (root / "requirements.txt").write_text("coverage>=7.0\n", encoding="utf-8")
            cmds: list[list[str]] = []

            def fake_subproc(
                cmd: list[str], **_kw: object
            ) -> subprocess.CompletedProcess[str]:
                cmds.append(list(cmd))
                return subprocess.CompletedProcess(cmd, 0)

            venv_py = str(root / ".venv" / "Scripts" / "python.exe")
            with patch(
                "tests_runner.env_discovery.subprocess.run", side_effect=fake_subproc
            ):
                _install_venv_deps(
                    venv_py,
                    tmp,
                    str(root / "pyproject.toml"),
                    str(root / "requirements.txt"),
                )
            self.assertTrue((root / ".venv" / ".deps_installed").is_file())
            self.assertTrue(any("-r" in c for c in cmds))
            self.assertTrue(any(f"{tmp}[dev]" in c for c in cmds))

            rel_cmds: list[tuple[list[str], dict[str, str]]] = []

            def fake_relaunch(
                cmd: list[str], **kw: object
            ) -> subprocess.CompletedProcess[str]:
                rel_cmds.append((list(cmd), dict(kw.get("env") or {})))
                return subprocess.CompletedProcess(cmd, 0)

            prev_active = os.environ.pop("TESTS_RUNNER_VENV_ACTIVE", None)
            try:
                with (
                    patch(
                        "tests_runner.runner.resolve_venv_python", return_value=venv_py
                    ),
                    patch(
                        "tests_runner.cli_args.subprocess.run",
                        side_effect=fake_relaunch,
                    ),
                ):
                    rc = run_cli(
                        tmp, ["--no-clipboard", "--console-log-file", "out.log"]
                    )
            finally:
                if prev_active is not None:
                    os.environ["TESTS_RUNNER_VENV_ACTIVE"] = prev_active
            self.assertEqual(rc, 0)
            self.assertEqual(rel_cmds[0][1].get("TESTS_RUNNER_VENV_ACTIVE"), "1")
            self.assertEqual(rel_cmds[0][0].count("--console-log-file"), 1)

    def test_audit_only_marks_suites_and_hooks_not_executed(self) -> None:
        """Exécute --audit-only sans lancer les suites ni les hooks E2E."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_valid_repo(root)
            (root / "pyproject.toml").write_text(
                '[tool.tests-runner]\nsuites = ["tests"]\n'
                '[tool.tests-runner.e2e_hooks]\ntests = "e2e.py"\n',
                encoding="utf-8",
            )
            rep = root / "audit_rep.txt"
            runner = ClipboardTestRunner(
                tmp, use_clipboard=False, audit_only=True, report_file=str(rep)
            )
            self.assertEqual(runner.run(), 0)
            rep_txt = rep.read_text(encoding="utf-8")
            self.assertIn(f"tests python ({root.name}) : non exécutés", rep_txt)
            self.assertIn("tests e2e (tests) : non exécutés", rep_txt)


if __name__ == "__main__":
    unittest.main()
