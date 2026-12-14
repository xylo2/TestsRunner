# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires pour la réparation des URLs GitHub tronquées."""

import unittest
from tests_runner.url_rules import get_canonical_segments, repair_text_content


class TestUrlRulesGithub(unittest.TestCase):
    """Vérifie la restauration contextuelle des liens GitHub tronqués."""

    def test_repairs_contextual_and_backtick_github_urls(self) -> None:
        """Restaure les URLs GitHub tronquées près d'un nom de dépôt."""
        _, _, gh = get_canonical_segments()
        raw: str = (
            f"Doc de `ProjectExporter` (`{gh}`).\n"
            f"- `TestsRunner` : `{gh}`\n"
            f"- `AIChromeExtension` / `WatchClipboard` : `{gh}`\n"
        )
        repaired, fixes = repair_text_content(raw, repo_name="ProjectExporter")
        self.assertGreaterEqual(fixes, 3)
        self.assertNotIn(f"`{gh}`", repaired)
        self.assertIn("/ProjectExporter`)", repaired)
        self.assertIn("/TestsRunner`", repaired)
        self.assertIn("/AIChromeExtension`", repaired)

    def test_preserves_already_complete_github_urls(self) -> None:
        """Ne modifie pas les URLs GitHub contenant déjà un chemin."""
        _, _, gh = get_canonical_segments()
        tr_url: str = "/".join((gh, "demo", "TestsRunner"))
        pe_git: str = "git+" + "/".join((gh, "demo", "ProjectExporter.git"))
        raw: str = f"- `TestsRunner` : `{tr_url}`\npip install {pe_git}\n"
        repaired, fixes = repair_text_content(raw, repo_name="ProjectExporter")
        self.assertEqual(fixes, 0)
        self.assertEqual(repaired, raw)
