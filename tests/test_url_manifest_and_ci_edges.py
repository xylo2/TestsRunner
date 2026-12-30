# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests comportementaux pour manifest.json MV3, CLI par défaut et CI GitHub."""

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
import zipfile

from tests_runner.github_ci_logs import (
    fetch_latest_failed_ci_logs,
    resolve_github_token,
)
from tests_runner.runner import run_cli
from tests_runner.url_fixer import repair_project_urls


class TestUrlManifestAndCiEdges(unittest.TestCase):
    """Vérifie la réparation MV3, les sorties CLI auto et les erreurs CI."""

    def test_repairs_chrome_manifest_wildcards_and_shared_temp_files(self) -> None:
        """Restaure matches MV3 altéré et supprime .tmp_shared_*."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sub = root / "ext"
            sub.mkdir()
            g_com: str = ".".join(("google", "com"))
            bad_manifest = {
                "manifest_version": 3,
                "name": "Ext",
                "content_scripts": [
                    {"matches": [f"*://https://*.{g_com}/*"], "js": ["c.js"]}
                ],
            }
            mf_path = sub / "manifest.json"
            mf_path.write_text(json.dumps(bad_manifest), encoding="utf-8")
            tmp_shared = sub / ".tmp_shared_block.py"
            tmp_shared.write_text("x = 1\n", encoding="utf-8")

            res = repair_project_urls(root)
            self.assertEqual(res.get("ext/manifest.json"), 1)
            self.assertFalse(tmp_shared.exists())
            repaired_txt = mf_path.read_text(encoding="utf-8")
            self.assertNotIn("*://https://", repaired_txt)
            self.assertIn(f"*://*.{g_com}/*", repaired_txt)

    def test_github_ci_logs_http_errors_gh_cli_and_tail_fallback(self) -> None:
        """Gère HTTP 403, repli gh auth token et logs sans motif d'erreur connu."""
        with patch.dict(
            "os.environ", {"GITHUB_TOKEN": "", "GH_TOKEN": ""}, clear=False
        ):
            with patch(
                "tests_runner.github_ci_logs.subprocess.run",
                return_value=subprocess.CompletedProcess(
                    [], 0, stdout="gho_cli_tok\n", stderr=""
                ),
            ):
                self.assertEqual(resolve_github_token(), "gho_cli_tok")

        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w") as zf:
            zf.writestr("job.txt", "Ligne normale 1\nLigne finale sans tag\n")
        runs_json = json.dumps(
            {"workflow_runs": [{"id": 42, "name": "Build", "head_branch": "dev"}]}
        ).encode("utf-8")

        def fake_get_tail(url: str, _tok: object) -> bytes:
            return zip_buf.getvalue() if url.endswith("/logs") else runs_json

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch(
                "tests_runner.github_ci_logs._github_get_bytes",
                side_effect=fake_get_tail,
            ),
        ):
            rc_tail, out_tail = fetch_latest_failed_ci_logs(
                tmp, repo="xylo2/App", token="t"
            )
            self.assertEqual(rc_tail, 1)
            self.assertIn("Ligne finale sans tag", out_tail)

            http_err = urllib.error.HTTPError("https://api", 403, "Forbidden", {}, None)
            with patch(
                "tests_runner.github_ci_logs._github_get_bytes", side_effect=http_err
            ):
                rc_http, out_http = fetch_latest_failed_ci_logs(
                    tmp, repo="xylo2/App", token="t"
                )
            self.assertEqual(rc_http, 1)
            self.assertIn("Erreur API GitHub (403)", out_http)

    def test_cli_default_output_filenames_and_coverage_stage_in_summary(self) -> None:
        """Génère <projet>_coverage.txt et <projet>_tests.summary.log sans argument."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proj = root / "DemoPkg"
            (proj / "src").mkdir(parents=True)
            (proj / "tests").mkdir(parents=True)
            (proj / "src" / "calc.py").write_text(
                '# SPDX-License-Identifier: GPL-3.0-or-later\n"""Calc."""\n\n'
                'def ok_fn() -> int:\n    """Ok."""\n    return 1\n',
                encoding="utf-8",
            )
            (proj / "tests" / "test_calc.py").write_text(
                '# SPDX-License-Identifier: GPL-3.0-or-later\n"""Test."""\n'
                "import unittest\nfrom calc import ok_fn\n\n"
                'class T(unittest.TestCase):\n    """Suite."""\n'
                '    def test_ok(self) -> None:\n        """Ok."""\n'
                "        self.assertEqual(ok_fn(), 1)\n",
                encoding="utf-8",
            )
            prev_cwd = os.getcwd()
            os.chdir(root)
            try:
                with redirect_stdout(io.StringIO()):
                    rc = run_cli(
                        str(proj),
                        ["--no-clipboard", "--coverage-file", "--console-log"],
                    )
            finally:
                os.chdir(prev_cwd)
            self.assertEqual(rc, 0)
            self.assertTrue((root / "DemoPkg_coverage.txt").is_file())
            sum_txt = (root / "DemoPkg_tests.summary.log").read_text(encoding="utf-8")
            self.assertIn("couverture de code : ok (100.0% >= 85.0%)", sum_txt)


if __name__ == "__main__":
    unittest.main()
