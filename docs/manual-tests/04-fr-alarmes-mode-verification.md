# Procédure manuelle n°4 — Interface en français, alarmes et mode vérification

Procédure réservée au propriétaire. **Aucune machine réelle ne doit être
connectée** : le seul contrôleur autorisé est le faux GRBL local fourni avec le
dépôt. Un arrêt logiciel ne remplace jamais un arrêt d’urgence matériel.

Cette procédure vérifie ce que les tests automatiques ne peuvent pas voir : le
chargement du français par FreeCAD lui-même, les bandeaux d’alarme et d’erreur,
et l’avertissement du mode vérification.

## Préparation

1. Dans FreeCAD, ouvre le Gestionnaire d’extensions (menu *Outils*), clique sur
   *Mise à jour* pour le dépôt personnalisé
   `https://github.com/RaphOlivier/freecad-cnc-control` (branche `main`), puis
   ferme et rouvre FreeCAD.
2. Menu *Édition > Préférences*, rubrique *Général*, onglet *Général*, liste
   *Langue* : choisis *Français*, clique sur *OK*, puis ferme et rouvre FreeCAD.
3. Dans un terminal ouvert dans le dossier du dépôt (celui qui contient
   `package.xml`), lance le faux GRBL :
   `python tools/fake_grbl_socket.py --port 23232 --control-port 23233 --feed-clock --delay 0.01`
   (sous Windows, `py` à la place de `python` si la commande n’est pas
   reconnue). Une ligne indiquant que le faux GRBL écoute sur `127.0.0.1:23232`
   doit s’afficher. Laisse la fenêtre ouverte.
4. Menu *Édition > Préférences*, rubrique *Contrôle CNC*, coche *Mode
   développeur*, clique sur *OK* et redémarre FreeCAD si le second panneau ne
   s’affiche pas ensuite.
5. Choisis l’atelier *Contrôle CNC* dans la liste des ateliers.

## Test A — Les textes sont en français

Attendu : le panneau affiche *Connexion*, *Connecter*, *Déconnecter*, *Détecter
les ports*, *Réglages GRBL ($$)* et *Tout copier*, et non leurs équivalents
anglais. Le second panneau s’intitule *Contrôle du faux GRBL (test
uniquement)*.

Si tout est resté en anglais : c’est le chargement du fichier de traduction par
FreeCAD qui échoue. Note la version de FreeCAD (menu *Aide > À propos de
FreeCAD*) et envoie-la avec une capture d’écran.

## Test B — Connexion au faux GRBL

1. Clique sur *Connecter le faux GRBL (socket)*.
2. Attendu : l’état passe à *Connecté* puis *Au repos* ; la version de GRBL
   s’affiche.

## Test C — Bandeau d’alarme et d’erreur en français

1. Dans *Contrôle du faux GRBL (test uniquement)*, mets le *Code d’alarme* à `1`
   puis clique sur *Injecter une alarme*.
2. Attendu : un bandeau commence par *Alarme 1 :* et parle d’une *butée de fin
   de course*, avec la consigne de cliquer sur *Déverrouiller ($X)*.
3. Clique sur *Déverrouiller ($X)* : le bandeau disparaît.
4. Mets le *Code d’erreur* à `20` et clique sur *Injecter une erreur*, puis
   envoie une commande MDI (*G-code MDI*, par exemple `G0 X1`, bouton *Envoyer
   en MDI*).
5. Attendu : un bandeau commence par *Erreur 20 :* et parle d’une commande
   *non prise en charge*.

## Test D — Mode vérification laissé actif

1. Dans la *Commande console*, tape `$C` et clique sur *Envoyer*.
2. Attendu : un bandeau *Le contrôleur est en mode vérification ($C) : les
   mouvements sont ignorés…* s’affiche.
3. Envoie `$C` une seconde fois.
4. Attendu : le bandeau disparaît quand l’état revient à *Au repos*.

## Ce que cette procédure ne couvre pas

Le garde-fou « interface figée » (pause automatique après 3 s sans battement)
n’est testé que par les tests automatiques : il faut figer FreeCAD pour le voir,
ce qui n’est pas à faire pendant un vrai job.

## En cas d’échec

Clique sur *Tout copier* dans l’onglet de la console, colle le texte dans ta
réponse et indique l’étape qui échoue.
