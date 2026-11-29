# Procédure manuelle n°3 — Marqueur 3D et avancement du trajet (E11)

Procédure réservée au propriétaire. **Aucune machine réelle ne doit être
connectée** : le seul contrôleur autorisé est le faux GRBL local fourni avec le
dépôt. Un arrêt logiciel ne remplace jamais un arrêt d’urgence matériel.

## Préparation

1. Ferme FreeCAD, puis depuis la racine du dépôt lance :

   ```sh
   bash tools/update_installed_addon.sh
   ```

   Confirme la mise à jour, puis redémarre FreeCAD. Vérifie que la version
   installée est bien `0.0.11`. Le bouton *Mise à jour* de l’Addon manager
   n’apparaît pas pour un dépôt personnalisé sans git (voir E10-03) ; la
   solution de repli reste désinstaller/réinstaller depuis le même dépôt.

2. Crée une pièce très simple (par exemple un carré de 40 × 40 mm) avec un Job
   CAM à une seule opération peu profonde, comme en procédure 02. Garde une vue
   3D ouverte : c’est elle qui affiche le tracé.

3. Depuis la racine du dépôt, lance le faux GRBL sur une boucle locale :

   ```sh
   python tools/fake_grbl_socket.py --port 23232 --feed-clock --delay 0.01
   ```

   Avec `--feed-clock`, le faux contrôleur respecte les avances `F` du
   G-code et les distances entre points : la durée du job se rapproche de la
   simulation CAM. Les déplacements rapides `G0` utilisent 3000 mm/min
   (modifiable avec `--rapid`), et les arcs sont approximés par leur corde.
   `--delay 0.01` sert de plancher pour que chaque ligne reste visible.
   Sans réglage, toutes les lignes sont traitées en quelques millisecondes et
   le tracé paraît passer directement du gris au vert : ce n’est pas un défaut
   de l’add-on. Ces réglages ne concernent que cet outil de test, jamais une
   machine réelle.

   Laisse cette fenêtre ouverte. Dans le panneau **CNC Control**, choisis
   **Socket**, saisis `127.0.0.1` et `23232`, puis clique sur **Connexion**.
   Aucun mouvement n’est lancé à la connexion.

## Tracé et progression

4. Sélectionne le **Job** dans l’arbre, puis clique sur **Envoyer le Job CAM
   sélectionné**. Résultat attendu : dans la vue 3D, le trajet complet
   apparaît en gris discret, et le compteur du panneau indique
   `Progress: 0/N`. Aucun nouvel objet n’apparaît dans l’arbre du document.

5. Dans la boîte de confirmation, accepte le job. Le *Preflight* n’est **pas**
   le mode vérification : c’est une vérification locale du G-code (limites,
   commandes refusées) qui ne déplace rien. La boîte suivante propose le mode
   vérification (`$C`) : choisis **Oui**. Résultat attendu : le compteur
   augmente ligne par ligne, mais le tracé gris reste le seul visible : le mode
   vérification ne doit jamais faire croire que de la matière a été enlevée.

6. Relance l’envoi, accepte la confirmation, puis choisis **Non** au mode de
   vérification pour le lancement réel. Résultat attendu : une portion vert
   clair du trajet apparaît progressivement, dans l’ordre des lignes envoyées,
   et finit par recouvrir tout le tracé gris quand le stream se termine. Le
   compteur affiche le nombre de lignes acquittées sur `N`. Avec l’horloge
   de l’étape 3, l’avancement suit les avances du G-code ; compare la durée
   avec la simulation CAM et note l’écart s’il reste important.

7. Pendant l’envoi, observe le marqueur rouge dans la vue 3D. Il doit suivre la
   position de travail rapportée par le faux GRBL, environ dix fois par
   seconde pendant le stream, puis se cacher après **Déconnexion**. Le tracé
   lui-même reste affiché jusqu’au prochain job.

8. Ferme le document, crée un nouveau document et ouvre une vue 3D. Résultat
   attendu : aucun tracé ni marqueur fantôme ne subsiste. Le prochain envoi de
   job recrée un tracé propre.

9. Arrête le faux GRBL avec **Ctrl+C**. Ne sauvegarde rien : le but est aussi
   de vérifier que l’add-on n’a ajouté aucun objet au document.

## Compte rendu

Rapporte à l’agent : version de FreeCAD, système d’exploitation, version
`0.0.11`, nombre de lignes `N`, présence et couleurs du tracé, progression du
compteur, comportement du marqueur, présence ou non d’objets supplémentaires
dans l’arbre, et toute
traceback Python dans la vue Rapport. Le tracé est dessiné dans les
coordonnées programme du G-code : il suppose que le zéro de la pièce
correspond à l’origine du document FreeCAD. Signale tout décalage visible.
