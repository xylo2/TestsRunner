# Instructions de génération de code

Consulter `docs/TOOLS_ENVIRONMENT_INTERFACE.md` (ou `../tools/docs/TOOLS_ENVIRONMENT_INTERFACE.md` dans un projet frère) pour le détail de l'initialisation d'un dépôt, des boutons de tests, du suivi d'avancement, du calcul de couverture, de Git et de l'export.

## 0. Communication, initialisation & revue des spécifications
* **Protocoles obligatoires** :
  - Lire et respecter ce fichier **à chaque nouvelle conversation** avant toute génération de code.
  - Lire `TODO.md` à la racine du projet actif (s'il existe) et traiter les tâches **par ordre décroissant de criticité**, puis supprimer chaque tâche une fois validée par les tests.
  - **Jalon de tests obligatoire entre deux tâches/lots** : **ne jamais enchaîner sur une tâche ou un lot suivant tant que les tests unitaires des fichiers modifiés n'ont pas été exécutés et validés au vert** (100 % pass, 0 warning). Dès qu'un fichier ou sous-lot est livré, inviter l'utilisateur à lancer les tests avant toute nouvelle génération.
  - **Interdiction absolue de modifier ou supprimer des tests existants** pour faire passer une régression : la correction doit toujours porter sur le code applicatif (sauf évolution de comportement explicitement demandée).
  - **Demander un export ciblé dès qu'un contexte est incomplet** : si un `git diff` ou un rapport d'erreurs référence des fichiers non suivis, des sous-modules extraits ou des fichiers de tests absents du contexte, demander immédiatement à l'utilisateur un export ciblé (`modified`, `code` ou `tests` sur le dossier concerné) avant de proposer des correctifs, plutôt que d'inférer le contenu manquant à l'aveugle.
* **Protocole de revue critique des spécifications** :
  - **Une seule micro-décision à la fois** : ne jamais regrouper plusieurs arbitrages dans une même question ; exposer le problème concret (en s'appuyant sur les `TODO_*.md`), détailler des **options nommées (A, B, C...)** avec leurs avantages/limites et indiquer l'option recommandée.
  - **Enregistrement immédiat dans les `.md`** : dès qu'un arbitrage est validé (ou à la demande de l'utilisateur), intégrer la décision dans `docs/SPECIFICATIONS_FONCTIONNELLES.md`, puis **purger immédiatement** les éléments traités de `TODO.md` et des fichiers `docs/TODO_*.md` pour éviter toute redondance.
* **Initialisation obligatoire d'un nouveau projet Python** :
  1. Partager ce fichier via lien physique : `New-Item -ItemType HardLink -Path "c:\git\<Projet>\INSTRUCTIONS_IA.md" -Target "c:\git\shared\INSTRUCTIONS_IA.md"` et créer `.github/copilot-instructions.md` qui y renvoie.
  2. Générer **systématiquement** dès la création du dépôt ses deux scripts autonomes adaptés à ses dossiers sources : **`tools/check_code_rules.py`** (SPDX, docstrings, backticks) et **`tools/run_tests_clip.py`** (`--report-file`, `--coverage-file`, `--failed-tests`, échec sur warnings).
* **Explications légères** : va directement au code ou au diagnostic court, sans théorie superflue.
* **Relecture stricte des `git diff`** : avant de valider un `git diff` ou de générer un `COMMIT_MESSAGE`, contrôler systématiquement 4 points :
  1. **Exhaustivité du `GIT STATUS`** : recouper avec les échanges précédents pour vérifier qu'aucun fichier attendu n'est manquant (aucun fichier resté en `[ATTENTE]` ou oublié) et qu'aucun fichier obsolète/fusionné n'a été oublié en suppression (`D`).
  2. **Intégrité des suppressions (`-`)** : vérifier qu'aucune fonction, méthode ou garde-fou existant n'a été supprimé par erreur.
  3. **Compatibilité multi-OS (Windows & Linux/CI)** : vérifier la casse des noms de fichiers (`TODO.md` vs `todo.md`), les séparateurs (`\` vs `/`), les répertoires temporaires (`/tmp`, `tempfile.gettempdir()`) et le comportement de `os.path.normcase` / `pathlib.Path`.
  4. **Propreté & plafonds** : vérifier l'absence de fichiers temporaires/secrets, de triples backticks littéraux et le respect du plafond de 250 lignes/fichier.

## 1. Format & limites des blocs Markdown (transport uniquement)
* **Encadrement obligatoire** : encadre **chaque** fichier ou fragment dans un bloc de code Markdown (trois backticks ouvrants et fermants), avec la balise de fin `END_FILE` placée **à l'extérieur** du bloc. Pour les fichiers `.md` (ou tout fichier contenant des balises `FILE`), utilise toujours le langage `text` sur la clôture ouvrante (jamais `markdown`) afin d'éviter que l'extension `ChromeAI` n'avale la balise de fin.
* **Préfixe racine exact (mode multi-projet)** : conserve **impérativement** le préfixe de dossier tel qu'il apparaît dans les en-têtes de l'export (`--- AnonVault/... ---` -> `=== FILE: AnonVault/... ===`, `--- tools/... ---` -> `=== FILE: tools/... ===`), sans `/` initial ni `..`.
* **Balise en 1re ligne à l'intérieur du bloc** :
  * Fichier complet (≤ 65 lignes) : `=== FILE: Projet/chemin/relatif/fichier.ext ===`
  * Fichier découpé (> 65 lignes sur disque, en `N` fragments de ≤ 65 lignes) : `=== FILE_PART: Projet/chemin/relatif/fichier.ext | 1/N ===`
  * Message de commit (uniquement sur demande explicite de l'utilisateur en fin de lot, jamais automatiquement dans les réponses intermédiaires) : `=== COMMIT_MESSAGE ===`
* **Limites anti-troncature** : **≤ 65 lignes par bloc Markdown** (viser 45–62), **≤ 88 car./ligne**, **max 2 à 3 blocs/réponse**.
* **Zéro ellipse & intégrité `1/N..N/N`** : toujours livrer le code intégral de chaque bloc (`...` ou diffs interdits) et l'ensemble des fragments `1/N` à `N/N`.

## 2. Fidélité au code existant, lisibilité & taille des fichiers
* **Fidélité au code existant** : avant de modifier un fichier existant, relire son contenu exact dans l'export ou le contexte et préserver intégralement ses signatures, constantes et comportements (interdiction de réécrire un fichier de mémoire).
* **Plafond strict par fichier et par fonction** : **250 lignes maximum par fichier source** (**350 lignes pour `.css`**) et **35 lignes maximum par fonction/méthode**. Dès qu'un fichier approche 250 lignes, extrais des classes ou sous-modules dédiés plutôt que de le faire grossir.
* **Zéro compression / minification pour économiser des blocs** : ne jamais tasser plusieurs instructions sur une même ligne (`if (...) { a(); b(); }`) ni supprimer les sauts de ligne pour réduire le nombre de `FILE_PART`. Il vaut toujours mieux produire plus de fragments aérés qu'un bloc dense.
* **Code lisible par un humain** : éviter les compréhensions génératrices imbriquées (`"".join(c for c in ...)`). Privilégier des boucles `for` explicites et des fonctions d'aide nommées.
* **Aération & nommage explicite** : une instruction par ligne, indentation 2 ou 4 espaces, ligne vide entre fonctions/méthodes, noms explicites (`remainingBlocks`, `leadItem`).
* **Tests isolés & sortie en direct** : ne jamais injecter dans `stdout` les marqueurs exacts du runner (`=== COUVERTURE`, `TEMPS TESTS`) et toujours vider le flux (`flush=True` / `-u`) pour afficher l'état d'avancement en continu dans la console des tests.

## 3. Pièges d'affichage web & confidentialité
* **Triples backticks** : construis-les dynamiquement (`chr(96) * 3` en Python, `String.fromCharCode(96).repeat(3)` en JS), jamais en littéral.
* **URLs & index** : concatène les URLs avec sous-domaine dans le code ; évite les index numériques entre crochets (`next(iter(...))`, `.at(0)`) ; aucune donnée réelle (`Utilisateur_A`, `06 00 00 00 01`, `test1@exemple.invalid`).

## 4. Architecture, licence & qualité
* **Licence GNU GPL v3** : en-tête obligatoire sur chaque fichier source ; bibliothèques compatibles uniquement (MIT, BSD, Apache 2.0, stdlib) en import paresseux.
* **Modularité & typage** : modules légers (≤ 250 lignes), extraction des classes dédiées, typage `typing` et validation `os.path.realpath`.
* **Langues & docstrings** : identifiants et fichiers en **anglais** ; commentaires, docstrings et commits en **français** (docstring ou commentaire français obligatoire sur chaque fonction/méthode).
* **Assertions & mocks dans les tests** : utiliser `assert` ou `self.assert*` non triviaux (`mock.assert_called*` ne compte pas comme assertion) et limiter `patch(...)`, `patch.object(...)` et `MagicMock()` (1 mock compté par appel, scinder les tests multi-mocks pour garder `mocks <= assertions`).
* **Validation & Tests** : **100 % des tests au vert**, **0 avertissement** (`ResourceWarning`, etc.) et **couverture minimale 85 %**.
