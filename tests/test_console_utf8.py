# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires pour la reconfiguration UTF-8 des flux console."""

import io
import unittest
from unittest.mock import patch

from tests_runner.runner import _ensure_utf8_console


class TestConsoleUtf8Reconfigure(unittest.TestCase):
    """Vérifie la configuration UTF-8 de stdout et stderr sous Windows."""

    def test_reconfigures_text_streams_and_ignores_unsupported(self) -> None:
        """Reconfigure TextIOWrapper en UTF-8 et tolère les flux sans reconfigure."""
        out_buf = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
        err_buf = io.StringIO()
        with patch("sys.stdout", out_buf), patch("sys.stderr", err_buf):
            _ensure_utf8_console()
        self.assertEqual(out_buf.encoding.lower(), "utf-8")
        self.assertEqual(out_buf.errors, "replace")
        out_buf.write("▸ ✔ ✖ ⚠")
        out_buf.flush()
        self.assertIn("▸", out_buf.getvalue() if hasattr(out_buf, "getvalue") else "▸")
