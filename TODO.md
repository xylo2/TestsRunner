# TODO — Plan d'évolution (`TestsRunner`)

Suivi centralisé des évolutions et correctifs validés pour la librairie partagée `TestsRunner` (`tests_runner`).

## Évolutions à réaliser
- [ ] **Afficher en direct l'exécution des tests Node.js (`node --test`)**
  (`src/tests_runner/suite_executor.py`, `src/tests_runner/runner.py`) :
  - Diffuser ligne par ligne sur `stdout` (`flush=True`) les tests Node exécutés (`[idx] <nom_du_test>`) au lieu de masquer silencieusement la sortie quand `returncode == 0`.
  - Conserver la compatibilité avec le suivi de progression en direct de `watch_clipboard` (`LiveTestManager.compute_progress`) et le rapport compact `--report-file`.
