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

### 2.1. Assainissement préalable & formatage Python (`url_fixer` & `code_formatter`)
Exécuté systématiquement en amont de toute suite de tests sur l'arborescence
du projet cible (en ignorant `.git`, `.venv`, `node_modules`, `build`, `dist`
ainsi que `extra_excluded_dirs`) :
* **Formatage Python automatique (`code_formatter`)** : en lancement local
  (désactivé en mode `--audit-only`, `--no-format` ou `auto_format = false`),
  exécute `ruff format --line-length 88` (ou `black --line-length 88` en
  repli s'il est installé dans `.venv` ou le `PATH`) avant l'audit statique.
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

### 2.2. Audit qualité statique (`code_rules`, `js_rules` & `code_size_checker`)
L'audit inspecte les répertoires configurés dans `source_dirs` (sinon `src/`,
ou la racine du projet) en excluant les dossiers de tests :
* **Conformité licence** : contrôle la présence du marqueur
  `SPDX-License-Identifier: GPL-3.0-or-later` dans les 300 premiers caractères
  des fichiers `.py` (hors `__init__.py`) et `.js` (désactivable via
  `require_spdx = false`). Non exigé sur `.css` et `.html`.
* **Documentation & mode `--fix`** : exige une docstring sur chaque module,
  classe et fonction/méthode Python,( et en mauvaise pratique un commentaire immédiatement avant chaque
  fonction JavaScript). Avec `--fix`, insère automatiquement l'en-tête SPDX et
  les docstrings/commentaires minimaux manquants en `.py` et `.js`(docstrings/commentaires automatiques sont une mauvaise pratique).
* **Intégrité syntaxique IA & compacité** : rejette tout fichier `.py`, `.js`,
  `.css` ou `.html` contenant trois backticks consécutifs littéraux. Bloque
  les lignes compactées en `.py` ainsi qu'en `.js` (dès 2 instructions séparées
  par `;` hors boucles `for`, ou > 88 caractères hors chaînes).
* **Gabarit du code (lignes effectives)** :
  * Le décompte de lignes des fichiers et des fonctions exclut les
    commentaires purs, les docstrings Python et les lignes vides.
  * *Erreur bloquante* si un fichier `.py` ou `.js` dépasse `max_file_lines`
    (250 lignes effectives par défaut ; avertissement dès 210) ou si un fichier
    `.css` dépasse 350 lignes effectives (avertissement dès 300). Aucune limite
    de lignes sur `.html`.
  * *Périmètre E2E dédié* : le lanceur E2E (`run_e2e_chromium.py`) et les
    fichiers `.py`/`.js` des répertoires `e2e/` sont audités systématiquement
    avec un plafond élargi (`warn_e2e_file_lines = 300`, `max_e2e_file_lines = 400`)
    tout en conservant les plafonds stricts sur les fonctions (`35` / `50`).
  * *Périmètre tests unitaires dédié* : les fichiers `test_*.py` et `*.test.js`
    des suites sont audités avec des seuils dédiés (`warn_test_file_lines = 350`,
    `max_test_file_lines = 450` par fichier ; `warn_test_function_lines = 60`,
    `max_test_function_lines = 90` par fonction ou bloc `test(...)` / `it(...)`).
  * *Avertissement* si une fonction source `.py` ou `.js` dépasse
    `warn_function_lines` (35 lignes effectives), et *erreur bloquante*
    au-delà de `max_function_lines` (50 lignes effectives).
  * *Restitution ciblée des dépassements de taille* : la section
    `=== AVERTISSEMENTS TAILLE ===` est masquée en cas d'échec (tests KO ou
    erreurs qualité bloquantes) et affichée uniquement en cas de succès dans la
    console, le rapport fichier et `<stem>.summary.log` ; les erreurs de taille
    (`> 250` / `> 50` lignes) sont également séparées en sous-sections
    `Fonctions trop longues :` et `Fichiers trop longs (...) :` dans
    `=== ERREURS QUALITÉ CODE ===`.

### 2.3. Chaîne TypeScript, contrôle syntaxique et exécution (`ts_builder`, `syntax_checker`, `env_discovery` & `suite_executor`)
* **Vérification et build TypeScript en cascade (`ts_builder`)** :
  * Détecte automatiquement `package.json` dans chaque suite et exécute
    `npm run typecheck` puis `npm run build` lorsqu'ils sont déclarés.
  * Arrêt en cascade : si `typecheck` échoue, ni `build` ni les tests Node.js
    ne sont lancés ; si `build` échoue, les tests Node.js ne sont pas lancés.
  * Chaque erreur est journalisée dans le suivi par étape et dans `<stem>.summary.log`.
* **Garde-fou syntaxique bloquant (actif même avec `--skip-audit`)** :
  * *Python* : analyse chaque fichier `.py` des dossiers sources et de la suite
    via `ast.parse` sans exécuter le code ; en cas d'erreur, la suite Python
    n'est pas lancée et retourne immédiatement en échec.
  * *Node.js* : si la suite contient des fichiers `*.test.js`, valide chaque
    fichier `.js` des sources et de la suite via `node --check` (timeout
    `15.0` s) ; en cas d'échec, la suite Node.js n'est pas lancée.
* **Bascule d'environnement** : relance automatiquement via l'exécutable
  `.venv` / `venv` du projet (ou de son répertoire parent) s'il n'est pas
  déjà actif, et localise `node` et `npm` dans `.venv` ou le `PATH`.
* **Exécution isolée `core` / `gui`** : sépare les tests purs et les tests
  Tkinter en deux workers parallèles avec diffusion en direct et protection
  anti-blocage (`STALL_TIMEOUT_SEC`).
* **Relance sélective** : lorsque `--failed-tests` (JSON, `|`, virgule ou
  `WATCH_CLIPBOARD_FAILED_TESTS`) est fourni, filtre récursivement l'arbre
  `unittest.TestSuite` sur les identifiants demandés.

### 2.4. Mesure de couverture & diagnostic CI (`coverage_report`, `coverage_combiner` & `github_ci_logs`)
* **Couverture combinée** : chaque worker isolé enregistre sa propre base
  `.coverage.<pid>.<uuid>` ciblant explicitement `source_dirs`
  (`config_file=False`), puis `ClipboardTestRunner` fusionne l'ensemble via
  `cov.combine(strict=False)` avant de calculer le taux global et de vérifier
  `--min-coverage`.
* **Diagnostic GitHub Actions (`github_ci_logs`)** : l'option `--ci-logs`
  (ou `fetch_latest_failed_ci_logs`) déduit automatiquement `owner/repo`
  depuis `git remote get-url origin`, récupère les derniers runs en échec et
  extrait les lignes d'erreur depuis les journaux ZIP des jobs KO.
