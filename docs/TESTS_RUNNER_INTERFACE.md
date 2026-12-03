# Contrat d'interface — TestsRunner (`tests_runner`)

Librairie partagée d'exécution de tests (Python `unittest` et Node.js `node --test`), d'assainissement d'URLs/artefacts IA, d'audit qualité et de calcul de couverture.

## Installation et point d'entrée

Installation via pip en mode éditable ou depuis GitHub :
```powershell
pip install -e c:\git\TestsRunner
pip install git+https://github.com/xylo2/TestsRunner.git
```

Fonctions et classes publiques principales du module `tests_runner` :
* `run_cli` : point d'entrée principal pour l'exécution des commandes.
* `ClipboardTestRunner`, `CoverageReporter`, `CoverageRow` : orchestration et couverture.
* Fonctions d'audit et de maintenance : `check_directory_rules`, `check_directory_sizes`, `repair_project_urls`, `cleanup_temp_files`, `parse_failed_tests_arg`.

## Utilisation CLI et configuration (`pyproject.toml`)

Le lanceur gère plusieurs arguments en ligne de commande (tels que `--no-clipboard`, `--report-file`, `--coverage-file`, `--failed-tests` et `--min-coverage`). Les paramètres de configuration personnalisables s'définissent dans la section `[tool.tests-runner]` du fichier `pyproject.toml` (répertoires sources, suites de tests, règles de conformité SPDX, seuils de couverture et de taille de fichiers).
