# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Point d'entrée du lanceur de tests autonome pour TestsRunner."""

import os
import sys

ROOT_DIR: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR: str = os.path.join(ROOT_DIR, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from tests_runner.runner import run_cli  # noqa: E402


def main() -> int:
    """Exécute le lanceur de tests sur la racine du dépôt TestsRunner."""
    return run_cli(project_root=ROOT_DIR, argv=sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
