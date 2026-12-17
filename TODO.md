# TODO — Plan d'évolution (`TestsRunner`)

Suivi centralisé des évolutions et correctifs validés pour la librairie partagée `TestsRunner` (`tests_runner`).

## Évolutions validées (prêtes à implémenter)
- [ ] **Formatage automatique Python (`ruff` / `black`) & option `--no-format` (Option A validée)** (`src/tests_runner/`, `pyproject.toml`, `docs/TESTS_RUNNER_INTERFACE.md`) :
  - Exécuter automatiquement `ruff format --line-length 88` (ou `black --line-length 88` en repli si présent) sur les répertoires sources `.py` avant l'audit qualité lors d'un lancement local (désactivé automatiquement en mode `--audit-only` pour la CI).
  - Ajouter le drapeau CLI `--no-format` (ainsi que la clé `auto_format = true/false` dans `[tool.tests-runner]`) permettant de désactiver la modification des fichiers à la volée, avec les tests unitaires dédiés.
- [ ] **Extraction des workflows et logs KO GitHub Actions (Option A validée)** (`src/tests_runner/github_ci_logs.py`, `src/tests_runner/runner.py`, `docs/TESTS_RUNNER_INTERFACE.md`) :
  - Ajouter un module standard (`urllib.request` + `json`, zéro dépendance externe) résolvant automatiquement `owner/repo` depuis `git remote get-url origin` et détectant le jeton via `GITHUB_TOKEN`, `GH_TOKEN` ou `gh auth token`.
  - Exposer l'option CLI `--ci-logs` (et une fonction publique `fetch_latest_failed_ci_logs`) récupérant les derniers runs GitHub Actions en échec (`conclusion=failure`), téléchargeant le journal du job KO et extrayant le résumé des erreurs (`FAIL:`, `ERROR:`, `##[error]`).

## Évolutions à discuter
- [ ] **Contrats d'interface machine (manifeste JSON généré depuis l'AST)** :
  - À discuter : conserver `docs/*_INTERFACE.md` comme référence pour les IA et générer automatiquement un manifeste JSON dérivé (options CLI, `__all__`, clés de config) pour vérifier la dérive en CI et simplifier la découverte côté `watch_clipboard`.
