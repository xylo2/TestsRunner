# Contrat d'interface — TestsRunner (`tests_runner`)

Librairie partagée d'exécution de tests unitaires (Python `unittest` et Node.js `node --test`), d'assainissement d'URLs/artefacts IA, d'audit qualité et de calcul de couverture.

## Installation dans un projet client

```powershell
pip install -e c:\git\TestsRunner
```

Ou depuis GitHub (dépôt `xylo2/TestsRunner`) :

```powershell
pip install git+https://github.com
```

## Utilisation dans `tools/run_tests_clip.py` d'un projet client

```python
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Point d'entrée du lanceur de tests déléguant à tests_runner."""

import os
import sys
from tests_runner import run_cli

if __name__ == "__main__":
    project_root: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.exit(run_cli(project_root=project_root, argv=sys.argv[1:]))
```

## Options CLI prises en charge (compatibles ChromeAI / `status_server.py`)

* `--no-clipboard` : désactive la copie automatique dans le presse-papier en cas d'échec.
* `--report-file <chemin>` : écrit le rapport d'exécution complet dans le fichier spécifié.
* `--coverage-file <chemin>` : active le traçage Python et génère le rapport de couverture dans le fichier cible.
* `--failed-tests "<ids>"` : filtre et relance uniquement les tests en échec précisés.

## Configuration complète par projet (`pyproject.toml`)

Toutes les clés sous `[tool.tests-runner]` sont optionnelles et surchargent les valeurs par défaut :

```toml
[tool.tests-runner]
suites = ["watch_clipboard", "export", "ChromeAI"]
require_spdx = true
max_file_lines = 250
warn_function_lines = 35
max_function_lines = 50
extra_excluded_dirs = ["archives", "datasets"]
temp_artifacts = ["rapport_temp.txt"]

[tool.tests-runner.canonical_domains]
"mon-domaine.fr" = "www.mon-domaine.fr"
