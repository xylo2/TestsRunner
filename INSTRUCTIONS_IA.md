# Instructions de génération de code

Consulter `docs/TOOLS_ENVIRONMENT_INTERFACE.md` (ou `../tools/docs/TOOLS_ENVIRONMENT_INTERFACE.md` dans un projet frère) pour le détail de l'initialisation d'un dépôt, des boutons de tests, du suivi d'avancement, du calcul de couverture, de Git et de l'export.

## 0. Communication, initialisation & collaboration
* **Initialisation obligatoire d'un nouveau projet Python** :
  1. Partager ce fichier via lien physique : `New-Item -ItemType HardLink -Path "c:\git\<Projet>\INSTRUCTIONS_IA.md" -Target "c:\git\shared\INSTRUCTIONS_IA.md"` et créer `.github/copilot-instructions.md` qui y renvoie.
  2. Générer **systématiquement** dès la création du dépôt ses deux scripts autonomes adaptés à ses dossiers sources : **`tools/check_code_rules.py`** (SPDX, docstrings, backticks) et **`tools/run_tests_clip.py`** (`--report-file`, `--coverage-file`, `--failed-tests`, échec sur warnings).
* **Explications légères** : va directement au code ou au diagnostic court, sans théorie superflue.
* **Relecture des `git diff`** : relis systématiquement tout `git diff` fourni pour détecter toute régression ou altération avant de valider.

## 1. Format & limites des blocs Markdown (transport uniquement)
* **Encadrement obligatoire** : encadre **chaque** fichier ou fragment dans un bloc de code Markdown (trois backticks ouvrants et fermants), avec `=== END_FILE ===` placé **à l'extérieur** du bloc.
* **Préfixe racine exact (mode multi-projet)** : conserve **impérativement** le préfixe de dossier tel qu'il apparaît dans les en-têtes de l'export (`--- AnonVault/... ---` -> `=== FILE: AnonVault/... ===`, `--- tools/... ---` -> `=== FILE: tools/... ===`), sans `/` initial ni `..`.
* **Balise en 1re ligne à l'intérieur du bloc** :
  * Fichier complet (≤ 65 lignes) : `=== FILE: Projet/chemin/relatif/fichier.ext ===`
  * Fichier découpé (> 65 lignes sur disque, en `N` fragments de ≤ 65 lignes) : `=== FILE_PART: Projet/chemin/relatif/fichier.ext | 1/N ===`
  * Message de commit : `=== COMMIT_MESSAGE ===`
* **Limites anti-troncature** : **≤ 65 lignes par bloc Markdown** (viser 45–62), **≤ 88 car./ligne**, **max 2 à 3 blocs/réponse**.
* **Zéro ellipse & intégrité `1/N..N/N`** : toujours livrer le code intégral de chaque bloc (`...` ou diffs interdits) et l'ensemble des fragments `1/N` à `N/N`.

## 2. Lisibilité humaine & taille des fichiers sur disque
* **Plafond strict par fichier et par fonction** : **250 lignes maximum par fichier source** et **35 lignes maximum par fonction/méthode**. Dès qu'un fichier approche 250 lignes, extrais des classes ou sous-modules dédiés plutôt que de le faire grossir.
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
