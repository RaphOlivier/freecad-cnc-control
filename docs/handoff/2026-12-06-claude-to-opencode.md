# Passation Claude → Opencode — 2026-12-06

Dépôt : https://github.com/RaphOlivier/freecad-cnc-control
État vérifié : `main` = `3d60064`, version `0.0.18`, CI verte (Linux, Windows, macOS).
Tests : `tests/core` + `tests/tools` = 221 réussis, `tests/gui` = 97 réussis, `ruff` propre.
Ce rapport est un résumé d'état et une liste de travail. `AGENTS.md` reste la référence pour les règles.

## 0. Contexte

- Le propriétaire est débutant pour les étapes pratiques (donner des commandes exactes, dire où cliquer, dire ce qui doit s'afficher). Il lit le français ; le code, les commentaires, les commits et la documentation du dépôt sont en anglais (les procédures `docs/manual-tests/` sont en français).
- Le propriétaire n'a pas de PC disponible en ce moment : **aucun test manuel (04, 05, 03) n'est fait**. Ne rien déclarer « validé sur machine » avant son rapport.
- Claude (session de chat) a poussé directement sur `main` jusqu'ici. Une seule IA à la fois sur le dépôt : faire `git pull` avant toute session, et lire `docs/PROGRESS.md`.

## 1. Règles de travail

- Un petit pas testé par commit, message en anglais. Mettre à jour `CHANGELOG.md`, `docs/DECISIONS.md` (ligne datée avec preuves `[V]` vérifié / `[A]` supposé) et `docs/PROGRESS.md`.
- Avant chaque push : `python -m pytest tests/core tests/tools -q`, `QT_QPA_PLATFORM=offscreen python -m pytest tests/gui -q`, `python -m ruff check freecad tests tools`. Après le push : vérifier la CI sur les trois systèmes.
- Écrire d'abord le test qui échoue, le voir échouer, puis corriger.
- Jamais de `--force`, jamais de réécriture de l'historique. Pas de changement de version dans `package.xml` sans l'accord du propriétaire.
- Ne jamais ouvrir un vrai port série ni se connecter à une machine réelle : faux GRBL uniquement.
- Aucun secret dans le dépôt, les commits ou les journaux.

## 2. Ce qui a été fait (Claude, 2026-12-01 → 2026-12-06)

| Commit | Contenu |
|---|---|
| `bf11f7f` | pyserial embarqué : le chargeur ajoutait mal `_vendor` ; chargement corrigé (`_load_pyserial`), erreur claire si absent, tests |
| `6ad110b` | Garde-fou « interface figée » effectif pendant un job (`on_tick` du streamer, battement enregistré hors file dans `Worker.submit`) ; table des messages GRBL réécrite d'après la liste officielle 1.1 ; traduction française complète (285 textes) + `.qm` + `tools/update_translations.py` |
| `c94ad47` | Test du battement indépendant de la résolution d'horloge (Windows ≈ 15 ms) |
| `d4deb29` | Bandeau pour un contrôleur resté en mode vérification (`$C`) |
| `4a01341` | `docs/manual-tests/04-fr-alarmes-mode-verification.md` |
| `b6e3a3e` | Post interne : nombres en décimales fixes (4 max), plus de `1e-05` ni de perte de précision |
| `30ad80f` | Checklist de première connexion corrigée (`MPos` après `$H`, reset pendant un mouvement → ALARM:3) |
| `39a6e79` | `PathOverlay.set_progress` ajoute seulement les nouveaux segments (AUDIT3-O) |

Autres changements du propriétaire relus et jugés bons : `0c96f54` (arcs complets, G55–G59 refusés, scène détruite) et `f5b3fa4` (checklist première connexion).

## 3. Travail à faire, par priorité

### P1 — Panneau : états des boutons avant le premier événement (à vérifier d'abord)
Constat dans un test sans affichage : sur un panneau fraîchement créé (`tests.gui.test_panel.make_panel`), `hold_button`, `unlock_button`, `home_button` et `console_send_button` sont activés alors que `gui/state_model.py` ne les autorise pas en état `Disconnected`. Le worker répond `not_connected`, donc pas de danger direct, mais l'interface ment.
- À vérifier : `panel_state.update_controls` est-il appelé à la construction ? Sinon l'appeler une fois avec l'état `Disconnected`.
- Test : panneau neuf → seuls *Connecter*, *Charger*, (*Contrôle préalable* si un job est chargé) sont actifs.
- Comparer aussi toute la table `ALLOWED` avec le tableau de l'audit (`docs/handoff/` ou `rapport-audit-2` si présent) : `start_job` et `console_send` sont autorisés en `Disconnected`, `play`/`resume` absents de `Check`.

### P2 — Écriture des réglages `$` (`gui/panel_settings.py`)
Chemin à relire avec soin : écrire `$n=valeur` change le comportement de la machine. Vérifier : refus pendant un job, validation numérique, confirmation pour `$RST=…`, `$H`-dépendants (`$22`, `$20`), journalisation. Ajouter des tests de refus.

### P3 — Repères de travail G54–G59 (F7)
Aujourd'hui les changements de repère G55–G59 sont refusés et G54 est supposé actif. Conception : lire `$G` (repère actif) et `$#` (décalages), suivre le repère actif pendant l'analyse du programme, calculer les bornes avec le décalage du repère réellement utilisé par chaque segment. Étendre le faux GRBL (`$G`, `$#`) et les tests. À ne faire qu'avec l'accord du propriétaire : change le comportement du contrôle préalable.

### P4 — Post interne : fin de programme
Le post interne (`core/cam_post.py`, secours quand le post FreeCAD n'est pas utilisé) n'ajoute pas d'arrêt de broche en fin de programme. Si `M3`/`M4` a été émis sans `M5` final, ajouter `M5`. Le chemin par défaut passe par le post de FreeCAD (`freecad_adapter/cam.py`, `exported_job`) : vérifier d'abord que ce chemin contient bien un `M5` final.

### P5 — Revue de code restante (non auditée en détail)
`freecad_adapter/commands.py`, `workbench.py` (enregistrement, activation), `gui/preferences*.py`, `gui/first_run.py`, `gui/dialogs.py`, `freecad_adapter/viewport_status.py`, `core/job_time.py`, `core/path_progress.py`.

### P6 — Documentation et paquet
- README : vérifier qu'il décrit le français (`tools/update_translations.py`), pyserial embarqué, les procédures manuelles.
- Publication 0.1.0 : **bloquée** tant que la procédure 05 n'a pas de rapport vert et sans l'accord du propriétaire sur le numéro. Préparer à l'avance : notes de version, tag `v0.1.0`, release GitHub.
- CI : ajouter une étape `python tools/update_translations.py --check` (modifier un workflow demande un droit que Claude n'a pas avec son jeton).

## 4. Hypothèses non vérifiées dans un vrai FreeCAD

- Chargement du français : `addLanguagePath(...)` + `updateLocale()` avec `CNCControl_fr.qm` (procédure 04, test A).
- Tracé 3D : `numVertices.setValues(start, n, values)` fait croître le champ Coin (procédure 03).
- Règle de course `[-course, 0]` du contrôle préalable (procédure 05, phase C : lire `MPos` après `$H`).

## 5. Pièges appris (à ne pas refaire)

- Windows : `time.monotonic()` a une résolution d'environ 15 ms ; ne jamais comparer deux lectures proches dans un test.
- Le watchdog ne doit pas être évalué seulement dans la boucle principale du worker : elle est bloquée pendant un job. Ne pas raccourcir l'intervalle de 3 s sans réfléchir (un feed hold arrête aussi une coupe laser/plasma sur place).
- pyserial embarqué doit rester non modifié ; son dossier parent est ajouté en dernier à `sys.path`.
- Toute nouvelle chaîne `_text("...")` exige : `python tools/update_translations.py`, traduire les entrées `unfinished`, puis `python tools/update_translations.py --compile`, et commiter le `.ts` **et** le `.qm`. Deux tests échouent sinon.
- `error:11` = ligne trop longue ; `error:14` = ligne de démarrage mémorisée. Ne pas changer le sens d'un code GRBL sans la documentation (https://github.com/gnea/grbl/wiki/Grbl-v1.1-Interface). Ne pas copier le texte de GRBL (GPL-3) : reformuler.
- Le jog doit rester en `$J=G21G91…` avec des nombres sans exposant.
- Les journaux de la CI ne sont pas lisibles depuis l'environnement de Claude : en cas d'échec Windows, raisonner sur les différences de plate-forme (horloge, encodage, chemins).
