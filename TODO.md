# TODO — Plan d'évolution (`TestsRunner`)

Suivi centralisé des évolutions pour la librairie partagée `TestsRunner` (`tests_runner`).

> **Règles de gestion** :
> - Ne pas proposer de découper les fichiers ou fonctions simplement signalés en avertissement de taille (`warning`) tant qu'aucune modification fonctionnelle ne rend ce découpage nécessaire.
> - Tout échec préalable dans une suite (`total_failed != 0`, ex. `watch_clipboard` KO) doit bloquer l'exécution des hooks E2E dépendants.
> - Ne pas proposer le découpage automatique AST des compréhensions ou appels de fonction > 88 colonnes : le formatage structurel reste délégué à `ruff` / `black` (décision validée).

*(Toutes les tâches prioritaires du plan d'évolution sont terminées.)*

## Évolutions à discuter
- [ ] **Contrats d'interface machine (manifeste JSON généré depuis l'AST)** :
  - À discuter : conserver `docs/*_INTERFACE.md` comme référence pour les IA et générer automatiquement un manifeste JSON dérivé (options CLI, `__all__`, clés de config) pour vérifier la dérive en CI et simplifier la découverte côté `watch_clipboard`.
