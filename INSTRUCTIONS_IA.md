# Instructions de génération de code

Consulter `docs/TOOLS_ENVIRONMENT_INTERFACE.md` (ou `../tools/docs/TOOLS_ENVIRONMENT_INTERFACE.md` dans un projet frère) pour l'initialisation d'un dépôt, les tests, la couverture et Git.

## 0. Protocoles de travail & revue des spécifications
* **Ordre & jalon de tests** : lire et respecter ce fichier à chaque conversation ; traiter `TODO.md` par criticité décroissante et supprimer chaque tâche validée. **Ne jamais enchaîner sur une tâche/lot suivant tant que les tests unitaires des fichiers modifiés ne sont pas passés au vert** (100 % pass, 0 warning).
* **Intégrité des tests & contexte** : **interdiction absolue de modifier ou supprimer des tests existants** pour masquer une régression (corriger le code applicatif, sauf évolution demandée). En CLI, lire directement les fichiers manquants ; en interface Web, demander un export ciblé (`modified`, `code` ou `tests`).
* **Micro-décisions & documentation** : soumettre **une seule micro-décision à la fois** avec options nommées (A, B, C...) et option recommandée (détails dans `ChromeAI/prompts/03_micro_decision_specs.md`). Dès validation, mettre à jour `docs/SPECIFICATIONS_FONCTIONNELLES.md` et purger `TODO.md` / `docs/TODO_*.md`.
* **Audit Git** : lors d'une vérification de `git diff`, appliquer strictement les contrôles de `ChromeAI/prompts/git_verify.md` (`02_audit_git_diff.md`).
* **Style de réponse** : aller directement au code ou au diagnostic court, sans théorie superflue.

## 1. Qualité, architecture & tests (tous environnements)
* **Fidélité & plafonds** : relire le fichier existant avant toute modification ; **250 lignes max par fichier source** (**350 lignes pour `.css`**) et **35 lignes max par fonction/méthode** (extraire des sous-modules dédiés avant dépassement).
* **Lisibilité & sécurité** : zéro minification/tassement sur une ligne, boucles explicites plutôt que compréhensions imbriquées, `flush=True` / `-u` dans les tests. Concaténer les URLs avec sous-domaine, éviter les index numériques entre crochets et toute donnée réelle.
* **Licence, langues & couverture** : en-tête **GNU GPL v3**, dépendances compatibles uniquement en import paresseux, validation `os.path.realpath`. Identifiants en **anglais**, docstrings/commentaires obligatoires et commits en **français**. Respecter `mocks <= assertions` dans les tests et **≥ 85 % de couverture**.

## 2. Mode Agent / CLI (`agy` & Gemini CLI)
* **Planification & transparence en direct** : avant toute lecture ou édition sur disque, expliquer **en une phrase courte** dans le chat ce qui est recherché ou modifié et pourquoi, afin d'éviter un défilement silencieux d'appels d'outils. Pour tout chantier multi-fichiers, rédiger un plan d'exécution concis (checklist des étapes et fichiers visés) et attendre validation avant d'éditer.
* **Édition directe** : lorsque des outils d'édition directe sur disque sont disponibles, modifier les fichiers directement et **ignorer intégralement la section 3**.

## 3. Format des blocs (`watch_clipboard` — UNIQUEMENT en interface Web)
* **Encadrement** : encadrer chaque fichier/fragment dans un bloc Markdown (langage `text` pour les `.md` ou tout fichier contenant des balises `FILE`), avec `=== END_FILE ===` **à l'extérieur** du bloc, et construire les triples backticks dynamiquement (`chr(96) * 3` / `String.fromCharCode(96).repeat(3)`).
* **Balise en 1re ligne** (préfixe racine exact sans `/` ni `..`, ex. `tools/...`) :
  - Fichier complet (≤ 65 lignes) : `=== FILE: Projet/chemin/fichier.ext ===`
  - Fichier découpé (> 65 lignes, en `N` fragments de ≤ 65 lignes) : `=== FILE_PART: Projet/chemin/fichier.ext | 1/N ===`
* **Plafonds anti-troncature** : **≤ 65 lignes par bloc** (viser 45–62), **≤ 88 car./ligne** (code), **max 2 à 3 blocs/réponse**, code intégral sans ellipse (`...`) et livraison complète de `1/N` à `N/N`.
