# Contrat d'interface — TestsRunner (`tests_runner`)

Librairie partagée d'exécution de tests unitaires (Python `unittest` et
Node.js `node --test`), d'assainissement d'URLs/artefacts IA, d'audit
qualité et de calcul de couverture.

## Installation dans un projet client

```powershell
pip install -e c:\git\TestsRunner
```

Ou depuis GitHub (dépôt `xylo2/TestsRunner`) :

```powershell
pip install git+https://github.com
```

## Point d'entrée public (`tests_runner`)

* `run_cli(project_root: str, argv: Optional[List[str]] = None) -> int`
* `ClipboardTestRunner` : orchestrateur principal (audit, exécution, rapport)
* `CoverageReporter` & `CoverageRow` : calcul de couverture AST/trace
* `check_directory_rules` & `check_directory_sizes` : audits qualité statique
* `repair_project_urls` & `cleanup_temp_files` : réparation URLs/SVG et purge
* `parse_failed_tests_arg` : découpage des identifiants `--failed-tests`

## Utilisation dans `tools/run_tests_clip.py` d'un projet client

```python
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Point d'entrée du lanceur de tests déléguant à tests_runner."""

import os
import sys
from tests_runner import run_cli

if __name__ == "__main__":
    root: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.exit(run_cli(project_root=root, argv=sys.argv[1:]))
```

## Options CLI prises en charge

* `--no-clipboard` : désactive la copie presse-papier en cas d'échec.
* `--report-file <chemin>` : écrit le rapport d'exécution dans le fichier cible.
* `--coverage-file <chemin>` : active le traçage Python et génère le rapport.
* `--failed-tests "<ids>"` : filtre et relance uniquement les tests en échec.
* `--min-coverage <float>` : échoue si la couverture globale est inférieure.

## Configuration complète par projet (`pyproject.toml`)

Toutes les clés sous `[tool.tests-runner]` sont optionnelles et surchargent
les valeurs par défaut :

```toml
[tool.tests-runner]
source_dirs = ["src"]
suites = ["watch_clipboard", "export", "ChromeAI"]
require_spdx = true
fail_on_warnings = false
min_coverage = 85.0
max_file_lines = 250
warn_function_lines = 35
max_function_lines = 50
extra_excluded_dirs = ["archives", "datasets"]
temp_artifacts = ["rapport_temp.txt"]

[tool.tests-runner.canonical_domains]
"mon-domaine.fr" = "www.mon-domaine.fr"
