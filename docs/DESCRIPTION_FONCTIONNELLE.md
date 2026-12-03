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

**TestsRunner** centralise ces garde-fous dans un package unique afin d'éviter
la duplication de scripts `tools/run_tests_clip.py` entre dépôts tout en
garantissant un comportement homogène.

---

## 2. Périmètre fonctionnel

### 2.1. Assainissement préalable des URLs, SVG et artefacts (`url_fixer`)
Exécuté systématiquement en amont de toute suite de tests sur l'arborescence
du projet cible (en ignorant `.git`, `.venv`, `node_modules`, `build`, `dist`
ainsi que `extra_excluded_dirs`) :
* **Purge des artefacts temporaires** : supprime à la racine `iaexport`,
  `verification_liens.txt` et tout fichier déclaré dans `temp_artifacts`.
* **Réparation des schémas et SVG corrompus** : restaure les namespaces SVG
  W3C, corrige les doubles protocoles, les schémas sans slash et les slashs
  manquants ou surnuméraires.
* **Normalisation des domaines canoniques** : unifie les domaines de
  référence ainsi que les correspondances déclarées dans
  `[tool.tests-runner.canonical_domains]`.
* **Traçabilité** : journalise dans le résumé final le nombre exact de
  fichiers réparés lorsqu'une correction a été appliquée.
### 2.2. Audit qualité statique (`code_rules` & `code_size_checker`)
L'audit inspecte les répertoires configurés dans `source_dirs` (sinon `src/`,
ou la racine du projet) en excluant les dossiers de tests :
* **Conformité licence** : contrôle la présence du marqueur
  `SPDX-License-Identifier: GPL-3.0-or-later` dans les 300 premiers caractères
  (désactivable via `require_spdx = false`).
* **Documentation** : analyse l'arbre syntaxique (AST) Python pour exiger une
  docstring sur chaque module, classe et fonction/méthode.
* **Intégrité syntaxique IA** : rejette tout fichier contenant trois backticks
  consécutifs littéraux.
* **Gabarit du code** :
  * *Erreur bloquante* si un fichier (`.py`, `.js`, `.css`, `.html`) dépasse
    `max_file_lines` (250 par défaut).
  * *Avertissement* si une fonction dépasse `warn_function_lines` (35).
  * *Erreur bloquante* si une fonction dépasse `max_function_lines` (50).

### 2.3. Découverte et exécution des tests (`suite_executor`)
* **Mode mono-projet** : découvre `tests/test_*.py` et `tests/*.test.js` à la
  racine du projet.
* **Mode multi-suites** : si `[tool.tests-runner] suites = [...]` est défini
  dans `pyproject.toml`, exécute séquentiellement chaque sous-projet déclaré.
* **Relance sélective** : lorsque `--failed-tests` est fourni, filtre
  récursivement l'arbre `unittest.TestSuite` sur les identifiants demandés.
* **Capture des avertissements** : intercepte tous les `warnings` Python et
  peut les rendre bloquants via `fail_on_warnings = true`.

### 2.4. Mesure de couverture (`coverage_report`)
Lorsque `--coverage-file` est activé :
1. Exécute les suites sous supervision de `trace.Trace(count=1, trace=0)`.
2. Calcule les lignes réellement exécutables de chaque fichier `.py` en
   filtrant les commentaires, lignes vides et docstrings (`ast` + `tokenize`).
3. Vérifie le seuil minimal `--min-coverage` (ou `min_coverage` dans
   `pyproject.toml`) si défini.

### 2.5. Restitution et intégration outillage (`runner`)
* **Sortie standard & code retour** : affiche le résumé (`SUCCÈS` ou `ÉCHEC`)
  et retourne `0` ou `1`.
* **Troncature & presse-papier** : limite le rapport d'erreur à 12 000
  caractères et le copie dans le presse-papier (sauf `--no-clipboard`).
