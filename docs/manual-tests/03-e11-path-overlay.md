# Procédure manuelle n°3 — Marqueur 3D et avancement du trajet (E11)

Procédure réservée au propriétaire. **Aucune machine réelle ne doit être
connectée** : le seul contrôleur autorisé est le faux GRBL local fourni avec le
dépôt. Un arrêt logiciel ne remplace jamais un arrêt d’urgence matériel.

## Préparation

1. Dans l’Addon manager, clique sur *Mise à jour* pour le dépôt personnalisé
   `https://github.com/RaphOlivier/freecad-cnc-control`, branche `main` (pas de
   release, tag ou ZIP), puis redémarre FreeCAD. Le propriétaire a confirmé le
   2026-11-29 que ce bouton apparaît et fonctionne, ce qui corrige l’analyse
   initiale (E10-03/E12-06). Si le panneau reste figé, ferme FreeCAD et lance
   le script ci-dessous, puis, en dernier recours, désinstalle/réinstalle depuis
   le même dépôt :

   ```sh
   bash tools/update_installed_addon.sh
   ```

   Vérifie la présence des quatre onglets **Connection**, **Program**, **Jog** et
   **Log** dans le dock **CNC Control**, et dans l’onglet Program des boutons
   **Load CAM job**, **Start job**, **Load .nc file…**, **Hold / pause**,
   **Resume**, **Stop program** et **Re-run loaded program**. Chaque bouton
   porte une icône ; les axes X/Y/Z du jog sont colorés en rouge/vert/
   bleu comme sur les senders classiques. La case **Clean G-code before sending**
   est décochée au départ.

   Vérifie aussi le second dock **Fake GRBL Control (test only)** : il contient
   la commande de lancement à copier, les champs de port, et les boutons
   **Status**, **Reset**, **Emergency stop**, **Zero now**,
   **Power off / link loss**, **Inject error**, **Inject alarm**, **Set MPos** et
   **Set WCO**. Ce dock ne parle qu’au faux GRBL ; aucun de ses boutons ne doit
   apparaître dans le panneau machine. La version annoncée par `package.xml`
   est rapportée dans le compte rendu ; ces changements ne sont pas encore
   publiés sous une nouvelle version.

2. Crée une pièce très simple (par exemple un carré de 40 × 40 mm) avec un Job
   CAM à une seule opération peu profonde, comme en procédure 02. Garde une vue
   3D ouverte : c’est elle qui affiche le tracé.

3. Depuis la racine du dépôt, lance le faux GRBL sur une boucle locale :

   ```sh
   python tools/fake_grbl_socket.py --port 23232 --control-port 23233 --feed-clock --delay 0.01
   ```

   Avec `--feed-clock`, le faux contrôleur respecte les avances `F` du
   G-code et les distances entre points : la durée du job se rapproche de la
   simulation CAM. Chaque mouvement est échantillonné 50 fois par seconde :
   les requêtes de position reçoivent des positions intermédiaires, tandis
   que l’acquittement de la ligne n’est envoyé qu’à la fin du mouvement.
   Le calcul de durée est maintenant le même que celui du panneau : les arcs
   utilisent leur longueur réelle, les unités `G20/G21` et les arrêts `G4`
   sont comptés, et les déplacements rapides `G0` utilisent 500 mm/min comme
   les réglages `$110-$112` du faux GRBL. `--rapid` modifie cette cadence
   uniquement dans l’outil ; garde la valeur par défaut pour comparer avec le
   temps affiché par le panneau. `--delay 0.01` sert de plancher pour que
   chaque ligne reste visible. `--control-port 23233` ouvre la seconde socket
   locale utilisée uniquement par le dock **Fake GRBL Control** ; elle ne
   transporte ni G-code ni octets temps réel de la machine.
   Sans réglage, toutes les lignes sont traitées en quelques millisecondes et
   le tracé paraît passer directement du gris au vert : ce n’est pas un défaut
   de l’add-on. Ces réglages ne concernent que cet outil de test, jamais une
   machine réelle.

   Laisse cette fenêtre ouverte. Dans le panneau **CNC Control**, clique sur
   **Connect fake GRBL** : le transport Socket, l’hôte `127.0.0.1` et le port
   `23232` sont choisis automatiquement et la connexion est demandée.
   Aucun mouvement n’est lancé à la connexion.

## Tracé et progression

4. Dans l’onglet **Program**, sélectionne le **Job** dans l’arbre, puis clique
   sur **Load CAM job**. Le panneau récupère automatiquement le G-code que le
   post-processeur du Job écrirait, sans ouvrir l’éditeur FreeCAD ni fichier
   intermédiaire. Ce clic ne lance rien : aucune boîte de confirmation, aucun
   preflight et aucun mouvement ne doivent apparaître. Résultat attendu : le
   résumé du job affiche les opérations, les références
   d’outils (`T1 …`), le temps CAM (`CycleTime`) et `Source: freecad-export`.
   Dans la vue 3D, le trajet complet apparaît en gris discret, et le compteur
   du panneau indique `Progress: 0/N`. Le cadre **Program** affiche toutes les
   lignes du G-code exporté, et **Time** affiche `0:00:00.0 / T` avec
   `remaining T` au format `h:mm:ss` (ou `h:mm:ss.s` sous 10 secondes) : `T`
   est la durée estimée du job. Aucun nouvel objet n’apparaît dans l’arbre du
   document. La case **Clean G-code before sending** est décochée : le G-code
   est envoyé tel quel, commentaires et espaces inclus. Si tu la coches avant
   de charger ou lancer un job, ces commentaires et espaces sont supprimés
   avant envoi. Dans les deux cas, le preflight refuse toujours les caractères
   `$`, `!`, `~`, `?`, les lignes de plus de 79 caractères et les dépassements
   de course. Changer la case après un preflight force un nouveau preflight.
   Le bouton **Start job** est maintenant actif.

5. Clique sur **Start job**. Dans la boîte de confirmation, accepte le job. Le *Preflight* n’est **pas**
   le mode vérification : c’est une vérification locale du G-code (limites,
   commandes refusées) qui ne déplace rien. La boîte suivante propose le mode
   vérification (`$C`) : choisis **Oui**. Résultat attendu : le compteur
   augmente ligne par ligne, mais le tracé gris reste le seul visible : le mode
   vérification ne doit jamais faire croire que de la matière a été enlevée.

6. Relance l’envoi avec **Start job**, accepte la confirmation, puis choisis **Non** au mode de
   vérification pour le lancement réel. Résultat attendu : une portion vert
   clair du trajet apparaît progressivement, dans l’ordre des lignes envoyées,
   et finit par recouvrir tout le tracé gris quand le stream se termine. Le
   compteur affiche le nombre de lignes acquittées sur `N`. Dans le cadre
   **Program**, la ligne en cours est surlignée et défilée automatiquement ;
   le libellé **Current line** répète son texte. Le libellé **Active
   parameters** expose le mouvement, les unités, le mode de distance, le
   plan, l’avance `F`, la vitesse de broche `S` et l’outil `T` actifs après
   cette ligne. La barre **Time** progresse pendant l’exécution et le libellé
   indique le temps écoulé, le total et le temps restant. Avec l’horloge de
   l’étape 3, l’avancement suit les avances du G-code ; compare la durée
   réelle avec le `T` affiché et avec la simulation CAM, et note l’écart s’il
   reste important.

7. Pendant l’envoi, observe le marqueur rouge dans la vue 3D. Il doit suivre la
   position de travail rapportée par le faux GRBL, environ quarante fois par
   seconde pendant le stream, avec un mouvement fluide le long de la ligne
   affichée dans **Current line**. Il se cache après **Déconnexion**. Le tracé
   lui-même reste affiché jusqu’au prochain job.

8. Ferme le document, crée un nouveau document et ouvre une vue 3D. Résultat
   attendu : aucun tracé ni marqueur fantôme ne subsiste. Le prochain envoi de
   job recrée un tracé propre.

9. Commandes classiques pendant un stream réel (choisis **Non** au mode
   vérification) :

   - Clique sur **Hold / pause** au milieu d’un mouvement long. Résultat
     attendu : `State: Hold`, la ligne surlignée et la barre **Time** se figent,
     le marqueur s’arrête ; le journal affiche `Real-time: hold`.
   - Clique sur **Resume**. Résultat attendu : `State: Run`, le marqueur et la
     barre reprennent ; le journal affiche `Real-time: resume`.
   - Clique sur **Feed +10%**, **Rapid 50 %** et **Spindle −10 %**. Résultat
     attendu : le libellé **Overrides** affiche par exemple
     `Feed 110%, Rapid 50%, Spindle 90%`, et le journal contient
     `Real-time: feed_increase_10`, `rapid_set_50`, `spindle_decrease_10`.
     Aucune ligne de G-code supplémentaire n’apparaît dans **Program** : ce
     sont des octets temps réel, jamais une file d’attente.
   - Relâche un jog continu avec **Jog cancel** (ou en relâchant le bouton
     d’axe). Résultat attendu : `Real-time: jog_cancel` et arrêt du marqueur.
   - Relance un job, puis clique sur **Stop program** pendant le stream.
     Résultat attendu : le journal affiche `Real-time: reset` puis
     `Soft reset: job stopped and GRBL buffers cleared` ; **Current line**
     revient à `-`, la barre s’arrête et le stream se termine sans attendre
     des `ok` perdus. Le faux GRBL affiche un nouveau banner. Le job approuvé
     est effacé : le prochain envoi exige une nouvelle confirmation et un
     nouveau preflight.
   - Relance un job, puis dans le dock **Fake GRBL Control (test only)**
     clique sur **Emergency stop**. Résultat attendu : le journal du panneau
     affiche une alarme `ALARM:1`, le stream s’arrête sans nouvel `ok`, et
     l’état passe `Alarm`. Le faux GRBL n’attend pas la fin du mouvement.
   - Clique ensuite sur **Zero now** dans le même dock. Résultat attendu :
     `MPos` et `WCO` passent à zéro immédiatement et l’état redevient `Idle`,
     sans `$H`, sans `G0 X0 Y0 Z0` et sans déplacement physique. Le bouton de
     remise à zéro rapide n’existe plus dans le panneau machine.
   - Clique sur **Status** puis **Reset** : le dock affiche un statut
     `<Idle|...>` et le terminal du faux GRBL réaffiche un banner après le
     soft reset.
   - Teste **Inject error** et **Inject alarm** sur un prochain job : la
     réponse choisie apparaît à la ligne suivante et le stream s’arrête selon
     le cas. Utilise **Set MPos** et **Set WCO** avec des triplets comme
     `10, -2.5, 3` pour préparer un scénario ; le statut affiché change sans
     mouvement.

   N’utilise ces commandes que sur le faux GRBL : sur une machine réelle, un
   reset peut perdre la position et exige un retour à l’origine explicite via
   une procédure manuelle séparée. L’add-on ne lance jamais `$H` ni un
   déplacement vers l’origine de lui-même.

10. Fichier exporté tel quel : dans FreeCAD, utilise **Post Process** sur le
    Job pour écrire un `.nc`, puis clique sur **Load .nc file…** et choisis
    ce fichier. Résultat attendu : le cadre **Program** contient exactement
    les lignes du fichier (y compris les commentaires d’en-tête), le résumé
    indique `Source: file`, et **Start job** devient actif sans qu’aucune boîte
    ne s’ouvre. Clique ensuite sur **Start job** : la même chaîne confirmation
    → preflight → mode vérification/exécution s’applique. Aucune réécriture
    CAM n’est effectuée.

11. Re-lancement du programme chargé : après un job terminé, une annulation ou
    un reset, clique sur **Re-run loaded program**. Résultat attendu : le bouton
    était désactivé avant le premier chargement, puis reste actif ; les lignes
    affichées dans **Program** sont exactement les mêmes, sans ré-export ni
    nouvelle lecture de fichier. La confirmation, le preflight et le choix du
    mode vérification sont redemandés : le journal contient
    `Re-running N loaded line(s)` puis une nouvelle ligne `Preflight:`. Si le
    Job CAM a été modifié entre-temps, utilise **Load CAM job** pour
    récupérer sa nouvelle exportation. Vérifie aussi que les icônes des boutons
    de connexion, temps réel, overrides, jog et job sont visibles et que leurs
    infobulles fonctionnent.

12. Contrôles de l’audit (toujours sans machine réelle). Les trois fichiers
    sont fournis dans `docs/manual-tests/fixtures/` ; le faux GRBL ne lit pas
    ces fichiers, c'est le panneau qui les charge avec **Load .nc file…** :

    - Charge `audit-long-line.nc`, puis clique sur **Start job**. Le preflight
      doit refuser le job avec un message indiquant plus de 79 caractères
      (`error:14`), que la case de nettoyage soit cochée ou non. Rien n’est
      envoyé au faux GRBL.
    - Relance le faux GRBL avec la commande de l’étape 3, charge
      `audit-long-job.nc`, clique sur **Start job** et choisis le mode réel,
      puis interromps l’outil avec **Ctrl+C** pendant l’envoi. Résultat attendu : le journal affiche
      `link_lost`, l’état passe à **Disconnected**, la ligne
      `Stream: sent …, acked …, completed False` apparaît, et rien ne repart
      automatiquement. Une nouvelle connexion est nécessaire ; le job approuvé
      est effacé.
    - Relance le faux GRBL avec l’injection d’erreur :

      ```sh
      python tools/fake_grbl_socket.py --port 23232 --control-port 23233 --feed-clock --delay 0.01 --error-at 12
      ```

      Charge `audit-error-20.nc`, puis clique sur **Start job** et choisis le
      mode réel. La 12e ligne de
      programme (commentaires et réglages `$$` exclus) reçoit `error:20`,
      que la case de nettoyage soit cochée ou non. Résultat attendu : le journal affiche
      `GRBL error 20`, la ligne `Stream: … completed False` apparaît, et le
      panneau ne reste pas en cours d’envoi. Avec la case de nettoyage décochée,
      les lignes de commentaire sont envoyées telles quelles ; avec la case
      cochée, elles partent vides. Dans les deux cas elles sont acquittées
      normalement.

13. Copie du journal : sélectionne une ou plusieurs lignes dans la liste du
    journal (Ctrl ou Shift pour plusieurs), puis clique sur **Copy selected
    lines** ou utilise **Ctrl+C**. Le clic droit propose les mêmes actions.
    **Copy all** copie tout le journal. Vérifie que la copie contient une ligne
    par entrée, dans l’ordre affiché, et que copier n’ajoute pas de ligne au
    journal.

14. Perte d’alimentation simulée : relance le faux GRBL si besoin, connecte le
    panneau, puis clique sur **Power off / link loss** dans le dock
    **Fake GRBL Control (test only)**. Résultat attendu : le dock affiche
    `OK power off` puis ses boutons de commande se désactivent ; la socket de
    données se ferme, le panneau machine affiche `link_lost` et passe en
    **Disconnected**. Relance le terminal pour reprendre : aucun redémarrage de
    FreeCAD n’est nécessaire.

15. Arrête le faux GRBL avec **Ctrl+C** s’il tourne encore. Ne sauvegarde rien :
    le but est aussi de vérifier que l’add-on n’a ajouté aucun objet au
    document.

## Compte rendu

Rapporte à l’agent : version de FreeCAD, système d’exploitation, version
annoncée par `package.xml`, présence des quatre onglets, nombre de lignes `N`,
références d’outils et temps CAM affichés, présence et couleurs du tracé,
progression du compteur, comportement du marqueur, surlignage de la ligne
active, valeurs des paramètres actifs, durée estimée `T` / durée réelle /
durée de la simulation CAM, absence de lancement au chargement, comportement
de Hold/Resume/Stop program/Jog cancel, comportement du dock
**Fake GRBL Control** (Emergency stop, Zero now, Status, Reset, injections,
Set MPos/Set WCO, Power off / link loss), absence de déplacement sur *Zero
now* et absence de ce bouton dans le panneau machine, valeurs d’overrides
affichées, résultat du chargement du `.nc` exporté, résultat du re-lancement,
refus de la ligne trop longue, journal `link_lost` après coupure du faux GRBL,
résultat de la copie d’une ou plusieurs lignes du journal, comportement de la
case de nettoyage, visibilité des icônes et infobulles, présence ou non
d’objets supplémentaires dans l’arbre, et toute traceback Python dans la vue
Rapport. Le tracé est dessiné dans les
coordonnées programme du G-code : il suppose que le zéro de la pièce
correspond à l’origine du document FreeCAD. Signale tout décalage visible.
