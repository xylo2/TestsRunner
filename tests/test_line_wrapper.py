# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires du découpage automatique des chaînes et commentaires > 88 col."""

import ast
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tests_runner.code_formatter import format_python_dirs
from tests_runner.code_rules import check_directory_rules
from tests_runner.js_line_wrapper import split_string_chunks, validate_js_batch
from tests_runner.line_wrapper import (
    wrap_directory_long_lines,
    wrap_js_long_lines,
    wrap_python_long_lines,
)
from tests_runner.suite_helpers import find_node_binary


class TestLineWrapper(unittest.TestCase):
    """Vérifie le découpage automatique Python, JS et TS <= 88 colonnes."""

    def _assert_no_callable_string_and_exec(self, wrapped: str) -> dict[str, object]:
        """Vérifie l'absence d'appel sur str dans l'AST et exécute le code."""
        tree = ast.parse(wrapped)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                self.assertNotIsInstance(node.func, ast.JoinedStr)
                if isinstance(node.func, ast.Constant):
                    self.assertNotIsInstance(node.func.value, str)
        ns: dict[str, object] = {}
        exec(compile(tree, "<test_line_wrapper>", "exec"), ns)
        return ns

    def test_wraps_python_long_string_fstring_docstring_and_comment(self) -> None:
        """Découpe chaîne, f-string, docstring et commentaire en validant AST."""
        src: str = (
            "# SPDX-License-Identifier: GPL-3.0-or-later\n"
            "# Copyright (C) 2026 Utilisateur_A\n"
            '"""Module de demonstration avec une docstring beaucoup trop longue qui depasse largement la limite de quatre-vingt-huit colonnes."""\n\n'
            "def build_message(user_name: str) -> str:\n"
            '    """Construit un message utilisateur détaillé."""\n'
            "    # Ce commentaire explicatif est volontairement tres long afin de depasser quatre-vingt-huit colonnes dans le bloc\n"
            '    intro = "Bonjour et bienvenue dans notre application de traitement securise des documents personnels"\n'
            '    detail = f"Utilisateur courant {user_name} connecte sur le poste local avec verification complete"\n'
            "    return intro + detail\n"
        )
        wrapped: str = wrap_python_long_lines(src, limit=88)
        ast.parse(wrapped)
        self.assertIn(")  # fmt: skip", wrapped)
        self.assertEqual(wrap_python_long_lines(wrapped, limit=88), wrapped)
        for line in wrapped.splitlines():
            self.assertLessEqual(len(line), 88, msg=f"Ligne > 88 : {line}")
        ns: dict[str, object] = {}
        exec(compile(wrapped, "<wrapped>", "exec"), ns)
        fn = ns["build_message"]
        assert callable(fn)
        res: str = str(fn("Alice"))
        self.assertIn("application de traitement securise", res)
        self.assertIn("Alice", res)

    def test_preserves_implicit_concat_and_parenthesized_strings(self) -> None:
        """Ne rajoute pas de parenthèses sur une concaténation implicite existante."""
        src: str = (
            "# SPDX-License-Identifier: GPL-3.0-or-later\n"
            '"""Docstring courte."""\n'
            "TEXT = (\n"
            '    "a"\n'
            '    "longue chaine de caracteres depassant quatre-vingt-huit colonnes dans une concatenation implicite"\n'
            ")\n"
            "BARE = (\n"
            '    "Premiere partie courte "\n'
            '    "seconde partie tres longue qui doit etre decoupee sans parenthese intermediaire autour"\n'
            ")\n"
        )
        wrapped: str = wrap_python_long_lines(src, limit=88)
        ast.parse(wrapped)
        for line in wrapped.splitlines():
            self.assertLessEqual(len(line), 88, msg=f"Ligne > 88 : {line}")
        ns: dict[str, object] = {}
        exec(compile(wrapped, "<concat>", "exec"), ns)
        self.assertTrue(str(ns["TEXT"]).startswith("alongue chaine"))
        self.assertIn("seconde partie tres longue", str(ns["BARE"]))

    def test_implicit_adjacent_strings_in_call_remain_executable(self) -> None:
        """Reproduit func("s1" "s2") multi-lignes et vérifie l'exécution sans TypeError."""
        src: str = (
            "def func(msg):\n"
            "    return msg\n\n"
            "result = func(\n"
            '    "longue_chaine_1_qui_depasse_largement_la_limite_de_quatre_vingt_huit_caracteres_ici_"\n'
            '    "longue_chaine_2_qui_depasse_largement_la_limite_de_quatre_vingt_huit_caracteres_ici_"\n'
            ")\n"
        )
        wrapped: str = wrap_python_long_lines(src, limit=88)
        ns = self._assert_no_callable_string_and_exec(wrapped)
        self.assertIn("longue_chaine_1_", str(ns["result"]))
        self.assertIn("longue_chaine_2_", str(ns["result"]))

    def test_messagebox_askyesno_implicit_concat_no_str_call(self) -> None:
        """Vérifie qu'une concaténation implicite dans un appel ne devient pas ("...")("...")."""
        src: str = (
            "class DummyBox:\n"
            "    @staticmethod\n"
            "    def askyesno(title, body):\n"
            "        return (title, body)\n\n"
            "messagebox = DummyBox()\n"
            "has_lots = True\n"
            "if has_lots and messagebox.askyesno(\n"
            '    "Relancer l\'anonymisation ?",\n'
            '    "Vos modifications sur les contacts découverts ont été enregistrées.\\n\\n"\n'
            '    "Voulez-vous relancer immédiatement l\'anonymisation avec ces règles mises à jour ?",\n'
            "):\n"
            "    ok = True\n"
        )
        wrapped: str = wrap_python_long_lines(src, limit=88)
        ns = self._assert_no_callable_string_and_exec(wrapped)
        self.assertIs(ns["ok"], True)

    def test_top_level_and_backslash_implicit_concat(self) -> None:
        """Vérifie une concaténation implicite au niveau module et avec backslash."""
        src: str = (
            'BANNER = "Première partie très longue de la chaîne de module qui dépasse largement " '
            '"deuxième partie adjacente"\n'
            "def build_msg():\n"
            '    text = "Première ligne très longue dans la fonction qui dépasse quatre-vingt-huit caractères " \\\n'
            '           "seconde ligne courte"\n'
            "    return text\n"
            "out = build_msg()\n"
        )
        wrapped: str = wrap_python_long_lines(src, limit=88)
        ns = self._assert_no_callable_string_and_exec(wrapped)
        self.assertIn("deuxième partie adjacente", str(ns["BANNER"]))
        self.assertIn("seconde ligne courte", str(ns["out"]))

    def test_preserves_escape_sequences_and_js_multi_strings(self) -> None:
        """Protège \\uXXXX, précédence + et découpe plusieurs chaînes JS sur une ligne."""
        sample = "Prefixe texte \\u00e9\\u00e8\\u00ea suite longue"
        chunks = split_string_chunks(sample, max_inner=18)
        self.assertTrue(all("\\u00" not in c or "\\u00e" in c for c in chunks))
        js_line = (
            'const pair = ["premiere chaine suffisamment longue pour etre coupee", '
            '"seconde chaine egalement tres longue sur la meme ligne"];\n'
        )
        with patch("tests_runner.line_wrapper.find_node_binary", return_value=None):
            wrapped_js = wrap_js_long_lines(js_line, limit=65, ext=".js")
        for line in wrapped_js.splitlines():
            self.assertLessEqual(len(line), 65, msg=f"Ligne JS > 65 : {line}")

    def test_preserves_fstring_with_braces_inside_slice_and_urls(self) -> None:
        """Ne casse pas une f-string avec expression longue ni une URL."""
        url_val: str = "https" + "://https://example.com" + ("segment/" * 12)
        src: str = (
            "# SPDX-License-Identifier: GPL-3.0-or-later\n"
            '"""Docstring courte."""\n'
            f'URL = "{url_val}"\n'
            'MSG = f"Valeur complexe : {very_long_expression_call(1, 2, 3, 4, 5, 6, 7, 8, 9, 10)}"\n'
            "NEST = f\"Dict avec accolades internes {data['a{b}']} et suite suffisamment longue pour etre coupee proprement\"\n"
        )
        wrapped: str = wrap_python_long_lines(src, limit=88)
        ast.parse(wrapped)
        self.assertIn(url_val, wrapped)
        self.assertIn("{very_long_expression_call", wrapped)
        self.assertIn("{data['a{b}']}", wrapped)

    def test_wraps_js_and_ts_comments_strings_and_template_literals(self) -> None:
        """Découpe commentaires '//', chaînes et template literals JS/TS > 88 col."""
        bt: str = chr(96)
        js_src: str = (
            "// Ce commentaire JavaScript depasse largement quatre-vingt-huit colonnes et doit etre coupe proprement\n"
            'const label = "Message de notification tres long affiche dans la barre d etat de l extension navigateur";\n'
            f"const tpl = {bt}Premiere ligne de template literal tres longue depassant quatre-vingt-huit colonnes sans variable\n"
            f"Deuxieme ligne courte{bt};\n"
            f"const tplDyn = {bt}Template dynamique avec variable ${{userName}} qui doit rester intact meme s il est tres long{bt};\n"
        )
        with patch("tests_runner.line_wrapper.find_node_binary", return_value=None):
            wrapped_js: str = wrap_js_long_lines(js_src, limit=88, ext=".js")
            wrapped_ts: str = wrap_js_long_lines(js_src, limit=88, ext=".ts")
        for out in (wrapped_js, wrapped_ts):
            self.assertIn(" +", out)
            self.assertIn("\\n", out)
            self.assertIn("${userName}", out)
            for line in out.splitlines():
                if "${userName}" not in line:
                    self.assertLessEqual(len(line), 88, msg=f"Ligne > 88 : {line}")

    def test_validate_js_batch_accepts_multiline_esm_and_rejects_broken(self) -> None:
        """Valide en une passe un module ES multi-lignes et rejette un fichier invalide."""
        node_bin = find_node_binary()
        if not node_bin:
            self.skipTest("Node.js absent")
        esm_ok: str = (
            "import {\n  alpha,\n  beta,\n} from './mod.js';\n"
            "export const msg = 'Bonjour ' +\n  'le monde';\n"
        )
        esm_bad: str = "import { x from './mod.js';\nexport const broken = (\n"
        invalid = validate_js_batch(
            {"ok.js": (esm_ok, esm_ok), "bad.js": (esm_bad, esm_bad)},
            node_bin=node_bin,
        )
        self.assertEqual(invalid, ["bad.js"])

    def test_batch_js_validation_skips_only_invalid_candidates(self) -> None:
        """Valide plusieurs fichiers JS en une passe et écarte les invalides."""
        with tempfile.TemporaryDirectory() as tmp:
            ok_js: Path = Path(tmp, "valid.js")
            bad_js: Path = Path(tmp, "broken.js")
            ok_js.write_text(
                "// SPDX-License-Identifier: GPL-3.0-or-later\n"
                "// Fonction greetOk.\n"
                "function greetOk() {\n"
                '  return "Chaine valide suffisamment longue pour etre decoupee automatiquement sur plusieurs lignes";\n'
                "}\n",
                encoding="utf-8",
            )
            bad_orig: str = (
                "// SPDX-License-Identifier: GPL-3.0-or-later\n"
                "// Fonction brokenFn.\n"
                "function brokenFn( {\n"
                '  return "Chaine dans un fichier invalide suffisamment longue pour declencher le decoupage";\n'
                "}\n"
            )
            bad_js.write_text(bad_orig, encoding="utf-8")
            with patch(
                "tests_runner.line_wrapper.validate_js_batch",
                return_value=[str(bad_js)],
            ) as mock_batch:
                count: int = wrap_directory_long_lines([tmp], tmp, limit=88)
            self.assertEqual(mock_batch.call_count, 1)
            self.assertEqual(count, 1)
            self.assertIn(" +", ok_js.read_text(encoding="utf-8"))
            self.assertEqual(bad_js.read_text(encoding="utf-8"), bad_orig)

    def test_autofix_and_formatter_integrate_line_wrapper(self) -> None:
        """Vérifie l'intégration dans check_directory_rules(--fix) et format."""
        with tempfile.TemporaryDirectory() as tmp:
            py_file: Path = Path(tmp, "long_mod.py")
            py_file.write_text(
                "def greet() -> str:\n"
                '    return "Une chaine de caracteres beaucoup trop longue qui depasse quatre-vingt-huit colonnes sans coupure"\n',
                encoding="utf-8",
            )
            violations_after_fix = check_directory_rules(
                tmp, require_spdx=True, auto_fix=True
            )
            self.assertEqual(violations_after_fix, [])

            js_file: Path = Path(tmp, "long_ui.js")
            js_file.write_text(
                "// SPDX-License-Identifier: GPL-3.0-or-later\n"
                "// Fonction alertUser.\n"
                "function alertUser() {\n"
                '  return "Texte beaucoup trop long dans une fonction JavaScript depassant quatre-vingt-huit colonnes";\n'
                "}\n",
                encoding="utf-8",
            )
            with patch(
                "tests_runner.code_formatter.find_python_formatter",
                return_value=None,
            ):
                tool_used = format_python_dirs([tmp], tmp, line_length=88)
            self.assertEqual(tool_used, "line_wrapper")
            self.assertEqual(check_directory_rules(tmp, require_spdx=True), [])


if __name__ == "__main__":
    unittest.main()
