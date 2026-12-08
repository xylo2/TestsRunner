# Contrat d'interface — TestsRunner (`tests_runner`)

Librairie partagée d'exécution de tests (Python `unittest` et Node.js `node --test`),
d'assainissement d'URLs/artefacts IA, d'audit qualité et de calcul de couverture.

## Installation et point d'entrée

Installation via pip en mode éditable depuis le dépôt local :
- `pip install -e c:\git\TestsRunner`
- Ou depuis GitHub (`xylo2/TestsRunner`).

Fonctions et classes publiques principales du module `tests_runner` :
* `run_cli(project_root: str, argv: Optional[List[str]] = None) -> int` :
  point d'entrée principal avec bascule automatique vers `.venv`/`venv` (local ou parent).
* `ClipboardTestRunner`, `CoverageReporter`, `CoverageRow` :
  orchestration, exécution parallèle isolée (`core` et `gui`), fusion `coverage.py`
  (`config_file=False`) et calcul de couverture.
* `run_unittest_suite(start_dir, top_level_dir, suite_label, test_filter=None, cov_data_file=None, cov_sources=None)` :
  exécute les lots `core` et `gui` dans des workers isolés en propageant les sources.
* Fonctions d'audit et de maintenance : `check_directory_rules`, `check_directory_sizes`,
  `repair_project_urls`, `cleanup_temp_files`, `parse_failed_tests_arg`.

## Options CLI et configuration (`pyproject.toml`)

Le lanceur expose les options en ligne de commande suivantes :
* `--fix` : insère automatiquement l'en-tête SPDX GPL v3 et les docstrings minimales
  manquantes avant l'audit.
* `--audit-only` : exécute uniquement les contrôles qualité et vérifie en mode lecture
  seule l'absence d'URLs/SVG non normalisés ou d'artefacts temporaires (sans lancer les tests).
* `--skip-audit` : exécute uniquement les suites de tests et la couverture en ignorant
  les audits statiques préalables (utile pour les matrices OS/Python en CI).
* `--min-coverage <float>` : fixe le taux minimal de couverture exigé (ex. `85`).
* `--no-clipboard`, `--report-file <path>`, `--coverage-file <path>`,
  `--coverage-pct-file <path>`, `--failed-tests <ids>` : options d'intégration
  presse-papier, rapports détaillés, export du pourcentage brut (`XX.X%`) et relance ciblée.

Les paramètres de configuration personnalisables se définissent dans la section
`[tool.tests-runner]` du fichier `pyproject.toml` (`source_dirs`, `suites`, `require_spdx`,
`fail_on_warnings`, `min_coverage`, `max_file_lines`, `warn_function_lines`,
`max_function_lines`, `extra_excluded_dirs`, `temp_artifacts`).
