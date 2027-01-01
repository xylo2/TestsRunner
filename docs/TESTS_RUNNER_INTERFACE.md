# Contrat d'interface — TestsRunner (`tests_runner`)

Librairie partagée d'exécution de tests (Python `unittest`, Node.js `node --test` et E2E),
d'assainissement d'URLs/artefacts IA, d'audit qualité et de calcul de couverture.

## Installation et point d'entrée

Installation via pip en mode éditable depuis le dépôt local :
- `pip install -e c:\git\TestsRunner`
- Ou depuis GitHub (`xylo2/TestsRunner`).

Fonctions et classes publiques principales du module `tests_runner` :
* `run_cli(project_root: str, argv: Optional[List[str]] = None) -> int` :
  point d'entrée principal avec bascule automatique vers `.venv`/`venv` (local ou parent)
  et synchronisation locale en mode éditable (`-e`) des dépôts frères déclarés dans
  `requirements-dev.txt` (hors CI).
* `sync_editable_dev_deps(venv_py: str, project_root: str) -> List[str]` (`tests_runner.editable_sync`) :
  détecte les entrées `-e ../<Frere>` présentes sur le disque local dans `requirements-dev.txt`
  et lie automatiquement via `pip install --no-deps -e` celles non encore installées en mode éditable
  (inactif sous `CI`, `GITHUB_ACTIONS`, `GITLAB_CI` ou `TF_BUILD`).
* `ClipboardTestRunner`, `CoverageReporter`, `CoverageRow` :
  orchestration, exécution parallèle isolée (`core` et `gui`), fusion `coverage.py`
  (`config_file=False`) et calcul systématique de couverture (seuil par défaut : `85.0 %`).
* `run_unittest_suite(tests_dir, top_level_dir, label, test_filter=None, cov_data_file=None, cov_sources=None, failed_collector=None)` :
  exécute la suite Python en streaming coloré `[idx/total]` avec pictos `✔`/`✖`/`⚠`.
* `run_node_tests(tests_dir, label="node", test_filter=None, v8_cov_dir="", runner_fn=None, failed_collector=None)` :
  exécute les fichiers `*.test.js` avec affichage en direct et collecte des échecs.
* Chaîne TypeScript & contrôle syntaxique préalable (`tests_runner.ts_builder`,
  `tests_runner.syntax_checker`) :
  - Détecte automatiquement `package.json` dans chaque suite et exécute en cascade
    `npm run typecheck` puis `npm run build` s'ils sont déclarés (arrêt immédiat
    en cascade : `typecheck` KO bloque `build` et les tests Node.js ; `build` KO
    bloque les tests Node.js ; erreurs remontées dans `<stem>.summary.log`).
  - `check_python_syntax(scan_dirs, base_dir) -> Tuple[int, List[str]]` (`ast.parse`),
    `check_node_syntax(scan_dirs, base_dir, node_bin=None) -> Tuple[int, List[str]]`
    (`node --check`, timeout `15.0` s) et `has_node_test_files(tests_dir) -> bool`.
* `format_python_dirs(scan_dirs, project_root, line_length=88) -> Optional[str]` &
  `wrap_python_long_lines`, `wrap_js_long_lines`, `wrap_file_long_lines`,
  `wrap_directory_long_lines` (`tests_runner.line_wrapper`, validation JS groupée
  en passe unique via `validate_js_batch`) :
  formate automatiquement les sources `.py` via `ruff format` ou `black` et découpe
  les chaînes, f-strings, template literals JS/TS sans `${...}`, docstrings et
  commentaires dépassant 88 colonnes avant l'audit qualité (désactivable via
  `--no-format` ou `auto_format = false`).
* `fetch_latest_failed_ci_logs(project_root, repo=None, token=None, limit=3) -> Tuple[int, str]` :
  interroge l'API GitHub Actions (`owner/repo` déduit de `origin`, jeton `GITHUB_TOKEN`,
  `GH_TOKEN` ou `gh auth token`) et extrait le résumé des erreurs des derniers runs KO.
* `ConsoleLogSession`, `strip_ansi`, `run_e2e_suite`, `find_e2e_script` &
  diagnostics Playwright (`attach_page_diagnostics`, `collect_page_dom_state`,
  `format_playwright_failure`, `ensure_e2e_diagnostic`) :
  journalisation brute de la console sans codes ANSI, exécution des suites/hooks E2E
  et remontée structurée (`stacktrace`, `pageerror`, `console.error`, extrait DOM)
  dans `<stem>.summary.log`.
* Fonctions d'audit et de maintenance : `check_directory_rules`, `check_directory_sizes`,
  `check_e2e_sizes`, `check_test_suite_sizes`,
  `measure_file_effective_lines(rel_path, source, config=None) -> Optional[Tuple[int, int, int]]`,
  `repair_project_urls`, `cleanup_temp_files`, `parse_failed_tests_arg`.
  Règles par extension : SPDX et docstrings/commentaires obligatoires sur `.py` (hors
  `__init__.py`) et `.js`, triples backticks bloqués sur `.py`/`.js`/`.css`/`.html`,
  compacité stricte sur `.py` et `.js` (`>= 2` instructions ou `> 88` car. hors chaînes),
  plafonds de lignes effectives (hors commentaires purs, docstrings et lignes vides)
  pour fichiers `.py`/`.js` (`210`/`250`), `.css` (`300`/`350`), E2E `run_e2e_chromium.py`
  et `e2e/` (`300`/`400`), tests unitaires (`350`/`450` fichier, `60`/`90` fonction/test),
  fonctions sources (`35`/`50`), et aucune limite de lignes sur `.html`.
## Options CLI et configuration (`pyproject.toml`)

Le lanceur expose les options en ligne de commande suivantes :
* `--fix` : insère automatiquement l'en-tête SPDX GPL v3 et les docstrings/commentaires
  minimaux manquants dans les fichiers `.py` et `.js` avant l'audit, et découpe les
  chaînes/commentaires dépassant 88 colonnes. Attention, problème. Les docstrings/commentaires manquants ajoutés sont une mauvaise pratique car ils n'apportent rien. La commande fix devra être corrigée pour ne conserver que l'entête et le découpage.
* `--no-format` : désactive le formatage automatique `ruff` / `black` et le découpage
  des lignes longues avant l'audit.
* `--ci-logs` : récupère et résume les journaux des derniers workflows GitHub Actions KO.
* `--audit-only` : exécute uniquement les contrôles qualité et vérifie en mode lecture
  seule l'absence d'URLs/SVG non normalisés ou d'artefacts temporaires (sans lancer les tests).
* `--skip-audit` : exécute uniquement les suites de tests et la couverture en ignorant
  les audits statiques préalables (utile pour les matrices OS/Python en CI).
* `--e2e` / `--e2e-strict` : lance les hooks E2E par suite déclarés dans
  `[tool.tests-runner.e2e_hooks]` dès que la suite concernée est OK (ou
  `run_e2e_chromium.py` global en l'absence de hooks).
* `--console-log [path]` / `--console-log-file [path]` : résout `<path>` depuis le
  dossier appelant (ou génère `<projet>_tests.log` si `<path>` est omis), duplique
  `stdout` sans codes ANSI (flush immédiat) et génère `<stem>.summary.log` (stacktraces
  KO intégrales, état `couverture de code` et erreurs qualité regroupées en cas d'échec).
* `--min-coverage <float>` : fixe le taux minimal de couverture exigé (défaut : `85.0`).
* `--no-clipboard`, `--report-file [path]`, `--coverage-file [path]`,
  `--coverage-pct-file [path]`, `--failed-tests <ids>` : options d'intégration
  presse-papier, rapports détaillés (`<projet>_report.txt` si omis), couverture détaillée
  (`<projet>_coverage.txt` si omis), pourcentage brut (`<projet>_coverage_pct.txt` si omis)
  et relance ciblée.

Les paramètres de configuration personnalisables se définissent dans la section
`[tool.tests-runner]` du fichier `pyproject.toml` (`source_dirs`, `suites`, `e2e_hooks`,
`require_spdx`, `auto_format`, `fail_on_warnings`, `min_coverage`, `max_file_lines`,
`warn_e2e_file_lines`, `max_e2e_file_lines`, `warn_test_file_lines`, `max_test_file_lines`,
`warn_test_function_lines`, `max_test_function_lines`, `warn_function_lines`,
`max_function_lines`, `extra_excluded_dirs`, `temp_artifacts`).
