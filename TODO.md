# TODO — Plan d'évolution (`TestsRunner`)

Suivi centralisé des évolutions et correctifs validés pour la librairie partagée `TestsRunner` (`tests_runner`).

## Évolutions à discuter
- [ ] **Contrats d'interface machine (manifeste JSON généré depuis l'AST)** :
  - À discuter : conserver `docs/*_INTERFACE.md` comme référence pour les IA et générer automatiquement un manifeste JSON dérivé (options CLI, `__all__`, clés de config) pour vérifier la dérive en CI et simplifier la découverte côté `watch_clipboard`.
