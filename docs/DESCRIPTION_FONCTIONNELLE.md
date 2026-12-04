# Description fonctionnelle — TestsRunner

## 1. Contexte et objectif

Dans un environnement de développement multi-projets assisté par IA générative,
deux familles de régressions apparaissent fréquemment :
1. **Altérations introduites par les interfaces web IA** : schémas d'URLs ou
   namespaces SVG tronqués/doublés lors du rendu HTML, triples backticks
   résiduels et fichiers temporaires oubliés.
2. **Dérive structurelle du code** : fichiers monolithiques dépassant la
   fenêtre de contexte optimale, fonctions trop longues, perte des en-têtes
   de licence ou des docstrings.

**TestsRunner** centralise ces garde-fous dans un package unique fonctionnant
**sans configuration par défaut** (auto-détection `.venv` local ou parent,
`src/`, suites mono ou multi-projets et liens GitHub du dépôt).

---

## 2. Périmètre fonctionnel

### 2.1. Assainissement préalable des URLs, SVG et artefacts (`url_fixer`)
Exécuté systématiquement en amont de toute suite de tests sur l'arborescence
du projet cible (en ignorant `.git`, `.venv`, `node_modules`, `build`, `dist`
ainsi que `extra_excluded_dirs`) :
* **Purge des artefacts temporaires** : supprime à la racine `iaexport`,
  `verification_liens.txt` et tout fichier déclaré dans `temp_artifacts`,
  ainsi que tous les fichiers `.tmp_shared_*` dans l'arborescence.
* **Approche hybride (table prioritaire + déduction dynamique)** :
  1. Applique en priorité les remplacements exacts déclarés dans
     `[tool.tests-runner.url_replacements]` si présents.
  2. Répare ensuite les namespaces SVG W3C, les schémas `http(s)` malformés,
     les commandes `git+...`, les badges CI `ci.yml` déduits du nom du
     dépôt courant et les liens vers les dépôts frères.
* **Normalisation des domaines canoniques** : unifie les domaines de
  référence ainsi que `[tool.tests-runner.canonical_domains]`.
### 2.2. Audit qualité statique (`code_rules` & `code_size_checker`)
L'audit inspecte les répertoires configurés dans `source_dirs` (sinon `src/`,
ou la racine du projet) en excluant les dossiers de tests :
* **Conformité licence** : contrôle la présence du marqueur
  `SPDX-License-Identifier: GPL-3.0-or-later` dans les 300 premiers caractères
  (désactivable via `require_spdx = false`).
* **Documentation & mode `--fix`** : analyse l'arbre syntaxique (AST) Python
  pour exiger une docstring sur chaque module, classe et fonction/méthode.
  Avec l'option CLI `--fix`, insère automatiquement l'en-tête SPDX et les
  docstrings minimales manquantes avant l'audit.
* **Intégrité syntaxique IA** : rejette tout fichier contenant trois backticks
  consécutifs littéraux.
* **Gabarit du code** :
  * *Erreur bloquante* si un fichier (`.py`, `.js`, `.css`, `.html`) dépasse
    `max_file_lines` (250 par défaut).
  * *Avertissement* si une fonction dépasse `warn_function_lines` (35).
  * *Erreur bloquante* si une fonction dépasse `max_function_lines` (50).

### 2.3. Découverte et exécution parallèle des tests (`env_discovery` & `suite_executor`)
* **Bascule d'environnement** : relance automatiquement via l'exécutable
  `.venv` / `venv` du projet (ou de son répertoire parent) s'il n'est pas
  déjà actif, et localise `node` dans `.venv` ou le `PATH`.
* **Exécution isolée `core` / `gui`** : sépare les tests purs et les tests
  Tkinter en deux workers parallèles avec diffusion en direct et protection
  anti-blocage (`STALL_TIMEOUT_SEC`).
* **Relance sélective** : lorsque `--failed-tests` (JSON, `|`, virgule ou
  `WATCH_CLIPBOARD_FAILED_TESTS`) est fourni, filtre récursivement l'arbre
  `unittest.TestSuite` sur les identifiants demandés.

### 2.4. Mesure de couverture (`coverage_report` & `coverage_combiner`)
* Chaque worker isolé enregistre sa propre base `.coverage.<pid>.<uuid>`
  ciblant explicitement `source_dirs` (`config_file=False`), puis
  `ClipboardTestRunner` fusionne l'ensemble via `cov.combine(strict=False)`
  avant de calculer le taux global et de vérifier `--min-coverage`.
