# TODO — Plan d'évolution (`TestsRunner`)

Suivi centralisé des évolutions et correctifs validés pour la librairie partagée `TestsRunner` (`tests_runner`).

## Évolutions à discuter
- [ ] **Contrats d'interface machine (manifeste JSON généré depuis l'AST)** :
  - À discuter : conserver `docs/*_INTERFACE.md` comme référence pour les IA et générer automatiquement un manifeste JSON dérivé (options CLI, `__all__`, clés de config) pour vérifier la dérive en CI et simplifier la découverte côté `watch_clipboard`.

- [ ] ** Gabarit du code** :
Erreur bloquante si un fichier (.py, .js, .css, .html) dépasse max_file_lines (250 par défaut).
Avertissement si une fonction dépasse warn_function_lines (35). => valable pour js aussi ?
Erreur bloquante si une fonction dépasse max_function_lines (50). => valable pour js aussi ?
globalement, par type de fichier, quelles sont les différences de prise en charge de la vérification de la qualité ?