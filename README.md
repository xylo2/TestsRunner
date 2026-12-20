# TestsRunner (`tests_runner`)

[![CI](https://github.com/xylo2/TestsRunner/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/xylo2/TestsRunner/actions/workflows/ci.yml)

**TestsRunner** est une librairie Python autonome (zéro dépendance externe)
conçue pour unifier l'exécution des tests automatisés, la réparation
systématique des URLs en amont des tests, le formatage Python, la chaîne
TypeScript, les contrôles qualité dédiés aux workflows IA et la couverture.

---

## Fonctionnalités clés

* **Assainissement et formatage préalable** :
  * Réparation des schémas d'URL altérés, namespaces SVG tronqués et
    doubles protocoles (`url_fixer`).
  * Purge automatique des artefacts temporaires (`iaexport`,
    `verification_liens.txt` et fichiers configurés).
  * Formatage Python automatique (`ruff format` ou `black --line-length 88`
    avant audit en local, désactivable via `--no-format` ou `auto_format`).
* **Exécution multi-langages, TypeScript & E2E** :
  * Détection automatique de `package.json` dans chaque suite et exécution
    en cascade `npm run typecheck` -> `npm run build` -> `node --test`
    (`ts_builder`).
  * Découverte et lancement automatique des suites Python (`unittest`),
    JavaScript (`node --test`) et E2E (`run_e2e_chromium.py` via `--e2e`
    ou `--e2e-strict`).
* **Affichage unifié, journalisation & CI GitHub Actions** :
  * Streaming en direct `[idx/total]` coloré (`✔`/`✖`/`⚠`), récapitulatif
    final commun et génération de `<stem>.summary.log` via
    `--console-log-file`.
  * Extraction des derniers workflows GitHub Actions en échec via `--ci-logs`.
* **Relance ciblée** : filtrage rapide des seuls tests en échec via
  `--failed-tests`.
* **Audit qualité statique (AST & regex)** :
  * Vérification des en-têtes `SPDX-License-Identifier: GPL-3.0-or-later`.
  * Vérification de la présence des docstrings (modules, classes, fonctions).
  * Blocage des séquences littérales de 3 backticks dans les sources.
  * Contrôle des seuils de taille (fichiers ≤ 250 lignes, avertissement > 35
    lignes/fonction, erreur > 50 lignes/fonction).
* **Couverture de code sans dépendance** : calcul ligne par ligne via les
  modules standard `trace`, `ast` et `tokenize` (avec seuil `--min-coverage`).
* **Intégration presse-papier & CI/IDE** : copie automatique du diagnostic
  tronqué en cas d'erreur et génération de rapports fichiers.
---

## Installation

### Mode développement local (recommandé pour vos projets frères)

~~~powershell
pip install -e c:\git\TestsRunner
~~~

### Depuis GitHub (dépôt `xylo2/TestsRunner`)

~~~powershell
pip install git+https://github.com/xylo2/TestsRunner.git
~~~

---

## Utilisation rapide

### 1. En ligne de commande

~~~powershell
run-tests-clip --no-clipboard --report-file rapport.txt --coverage-file cov.txt --console-log-file console.log
~~~

### 2. Via le point d'entrée d'un projet (`tools/run_tests_clip.py`)

~~~python
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Point d'entrée du lanceur de tests déléguant à tests_runner."""

import os
import sys
from tests_runner import run_cli

if __name__ == "__main__":
    root: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.exit(run_cli(project_root=root, argv=sys.argv[1:]))
~~~

### 3. Configuration par projet (`pyproject.toml`)

~~~toml
[tool.tests-runner]
source_dirs = ["src"]
suites = ["watch_clipboard", "export", "ChromeAI"]
require_spdx = true
auto_format = true
fail_on_warnings = false
min_coverage = 85.0
max_file_lines = 250
warn_function_lines = 35
max_function_lines = 50
extra_excluded_dirs = ["archives"]
temp_artifacts = ["rapport_temp.txt"]

[tool.tests-runner.canonical_domains]
"mon-domaine.fr" = "www.mon-domaine.fr"
~~~

---

## Documentation complémentaire

* [Description fonctionnelle détaillée](docs/DESCRIPTION_FONCTIONNELLE.md)
* [Contrat d'interface technique](docs/TESTS_RUNNER_INTERFACE.md)

## Licence

Distribué sous licence **GNU General Public License v3.0 ou ultérieure**
(`GPL-3.0-or-later`).
