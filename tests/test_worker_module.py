# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires directs du module worker (`tests_runner.worker`)."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from tests_runner.worker import run_worker_session

class TestWorkerModule(unittest.TestCase):
    """Vérifie l'exécution directe du module worker (ok, skip, fail)."""

    def test_run_worker_session_emits_events_and_summary_json(self) -> None:
        """Produit les événements JSON __TOTAL__, __EVENT__ et __WORKER_JSON__."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tests_dir = root / "tests"
            tests_dir.mkdir()
            test_file = tests_dir / "test_sample.py"
            test_file.write_text(
                "import unittest\n\n"
                "class Demo(unittest.TestCase):\n"
                "    def test_pass(self):\n"
                "        self.assertEqual(1 + 1, 2)\n"
                "    @unittest.skip('ignore')\n"
                "    def test_skipped(self):\n"
                "        pass\n"
                "    def test_fail(self):\n"
                "        self.assertEqual(1, 2)\n",
                encoding="utf-8",
            )
            argv = [
                json.dumps([str(test_file)]),
                str(root),
                str(root),
                "Demo",
                json.dumps([]),
                "",
                json.dumps([str(root)]),
            ]
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = run_worker_session(argv)
            self.assertEqual(rc, 0)
            lines = buf.getvalue().splitlines()
            self.assertIn("__TOTAL__:3", lines)
            events = [
                json.loads(ln[len("__EVENT__:"):])
                for ln in lines
                if ln.startswith("__EVENT__:")
            ]
            statuses = {ev["name"]: ev["status"] for ev in events}
            self.assertEqual(statuses["Demo.test_pass"], "ok")
            self.assertEqual(statuses["Demo.test_skipped"], "skip")
            self.assertEqual(statuses["Demo.test_fail"], "fail")
            summary_line = next(
                ln for ln in lines if ln.startswith("__WORKER_JSON__:")
            )
            summary = json.loads(summary_line[len("__WORKER_JSON__:"):])
            self.assertEqual((summary["total"], summary["failed"]), (3, 1))
            self.assertIn("ÉCHECS Demo (1/3)", summary["diag"])

if __name__ == "__main__":
    unittest.main()
