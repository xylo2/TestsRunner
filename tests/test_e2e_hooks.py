# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires pour les hooks E2E conditionnels par suite."""

from pathlib import Path
import tempfile
import unittest

from tests_runner.config_loader import load_project_config
from tests_runner.stage_tracker import ExecutionContext, execute_all_suites


def _create_suite(root: Path, name: str, js_ok: bool = True) -> None:
    """Crée une suite minimale avec un test Node.js."""
    tests_dir = root / name / "tests"
    tests_dir.mkdir(parents=True, exist_ok=True)
    body = "assert.strictEqual(1, 1);" if js_ok else "assert.strictEqual(1, 2);"
    (tests_dir / "demo.test.js").write_text(
        f"import test from 'node:test';\n"
        f"import assert from 'node:assert';\n"
        f"test('ok', () => {{ {body} }});\n",
        encoding="utf-8",
    )


class TestE2EHooks(unittest.TestCase):
    """Vérifie le déclenchement conditionnel et le statut SKIP des hooks E2E."""

    def test_parse_e2e_hooks_in_pyproject(self) -> None:
        """Charge [tool.tests-runner.e2e_hooks] via load_project_config."""
        toml_txt = (
            "[tool.tests-runner]\n"
            'suites = ["SuiteA", "SuiteB"]\n'
            "[tool.tests-runner.e2e_hooks]\n"
            'SuiteA = "e2e_a.py --fast"\n'
            'SuiteB = "e2e_b.py"\n'
        )
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "pyproject.toml").write_text(toml_txt, encoding="utf-8")
            loaded = load_project_config(tmp)
            self.assertEqual(loaded["e2e_hooks"]["SuiteA"], "e2e_a.py --fast")
            self.assertEqual(loaded["e2e_hooks"]["SuiteB"], "e2e_b.py")

    def test_prior_suite_failure_blocks_downstream_e2e_hook(self) -> None:
        """Un échec sur une suite amont bloque les hooks E2E suivants."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_suite(root, "SuiteAmont", js_ok=False)
            _create_suite(root, "SuiteAval", js_ok=True)
            marker = root / "hook_ran.txt"
            hook_script = root / "run_hook.py"
            hook_script.write_text(
                f"from pathlib import Path\nPath({str(marker)!r}).write_text('ran')\n",
                encoding="utf-8",
            )
            ctx = ExecutionContext(
                project_root=tmp,
                config={
                    "suites": ["SuiteAmont", "SuiteAval"],
                    "e2e_hooks": {"SuiteAval": "run_hook.py"},
                },
                run_e2e=True,
            )
            total, failed, _ = execute_all_suites(
                ctx,
                py_runner=lambda *_a, **_kw: (0, 0, ""),
                node_checker=lambda *_a, **_kw: (1, []),
                node_runner=lambda _d, lbl, **_kw: (
                    (1, 0, "") if "SuiteAval" in lbl else (1, 1, "FAIL JS")
                ),
            )
            self.assertEqual((total, failed), (2, 1))
            self.assertFalse(marker.exists())
            self.assertIn("tests e2e (SuiteAval) : non exécutés", ctx.stages.lines)

    def test_e2e_skip_output_marks_stage_not_executed(self) -> None:
        """Classe un script E2E retournant [E2E][SKIP] en non exécutés."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _create_suite(root, "SuiteOk", js_ok=True)
            skip_script = root / "skip_e2e.py"
            skip_script.write_text(
                "print('[E2E][SKIP] Playwright absent.', flush=True)\n",
                encoding="utf-8",
            )
            ctx = ExecutionContext(
                project_root=tmp,
                config={
                    "suites": ["SuiteOk"],
                    "e2e_hooks": {"SuiteOk": "skip_e2e.py"},
                },
                run_e2e=True,
            )
            total, failed, _ = execute_all_suites(
                ctx,
                py_runner=lambda *_a, **_kw: (0, 0, ""),
                node_checker=lambda *_a, **_kw: (1, []),
                node_runner=lambda *_a, **_kw: (1, 0, ""),
            )
            self.assertEqual((total, failed), (1, 0))
            self.assertIn("tests e2e (SuiteOk) : non exécutés", ctx.stages.lines)


if __name__ == "__main__":
    unittest.main()
