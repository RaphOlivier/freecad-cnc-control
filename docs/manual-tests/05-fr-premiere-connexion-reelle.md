# Procédure manuelle n°5 — Première connexion supervisée à la machine réelle

Procédure réservée au propriétaire. C’est la **première fois** que l’add-on
parle à un vrai contrôleur GRBL. Elle se fait par étapes courtes, avec la main
sur l’arrêt d’urgence matériel, et **sans lancer de programme**.

> **Sécurité.** Un arrêt logiciel (Pause, Stop, Reset) ne remplace jamais
> l’arrêt d’urgence matériel. Garde le bouton d’arrêt d’urgence à portée de
> main et sache comment couper l’alimentation de la broche et des moteurs.
> Si un mouvement, un bruit ou une alarme ne correspond pas à ce qui est
> demandé, coupe l’alimentation et arrête la procédure.

## Ce que cette procédure vérifie

- la liaison série réelle (port, débit, permissions) et l’état GRBL ;
- les réglages `$$` lus sans rien modifier ;
- le signe de `MPos` après une prise d’origine (`$H`), qui conditionne la règle
  de sécurité `[-travel, 0]` du pré-vol ;
- un premier déplacement **demandé à la main**, puis la chaîne Pause / Reprendre
  / Reset ;
- le zéro de travail (`G10 L20 P0`), sans mouvement.

## Préparation

1. Machine sous tension, arrêt d’urgence dégagé et testé selon le fabricant.
2. Broche **à l’arrêt**, outil dégagé de la pièce, zone de travail libre.
3. Câble USB branché. Sous Linux, l’utilisateur doit avoir accès au port
   (groupe `dialout` ou règle udev ; sinon `Permission denied`).
4. Note le port et le débit attendus (souvent `115200`). Ne devine pas : si le
   débit est faux, GRBL ne répond pas et rien ne bouge.
5. Ferme tout autre logiciel qui pourrait ouvrir le port (Candle, bCNC, un
   terminal série, le faux GRBL sur le même port).

## Phase A — Connexion, sans mouvement

1. Dans FreeCAD, ouvre l’atelier *Contrôle CNC*.
2. Onglet *Connexion* : *Type de liaison* = *Série*, *Port* = le port réel
   (par exemple `/dev/ttyUSB0` ; *Détecter les ports* les liste), *Bauds* = le
   débit du contrôleur.
3. Clique sur *Connecter*.
4. Attendu, sans aucun mouvement :
   - *Liaison* passe à *Connecté* ;
   - *État de la machine* affiche *Au repos* ou *Alarme* ;
   - *Version de GRBL* affiche `1.1...` ;
   - *MPos* et *WPos* affichent des nombres.
5. Si l’état est *Alarme*, ne force rien : clique sur *Déverrouiller ($X)*
   seulement si tu sais pourquoi l’alarme est là. Note le code affiché.
6. Clique sur *Déconnecter*, vérifie que le lien repasse à *déconnecté*, puis
   reconnecte. Deux connexions de suite doivent réussir.

**Arrêt immédiat si** : la machine bouge à la connexion, la broche démarre, ou
un axe part en butée. Coupe l’alimentation et note ce qui s’est passé.

## Phase B — Lecture seule des réglages `$$`

1. Dans le groupe *Réglages GRBL ($$)*, clique sur *Lire les réglages ($$)*.
2. Ne clique **pas** sur *Écrire la sélection ($x=valeur)*.
3. Recopie au moins ces valeurs dans le rapport :
   - `$20` (soft limits), `$21` (hard limits), `$22` (homing), `$23` (homing
     direction) ;
   - `$100`–`$102` (pas/mm), `$110`–`$112` (vitesses rapides) ;
   - `$120`–`$122` (accélérations), `$130`–`$132` (course maximale).
4. Compare `$130`–`$132` au course réelle de la machine. Si une valeur est
   fausse, **ne la corrige pas ici** : c’est une modification de configuration
   à faire dans une séance dédiée.

## Phase C — Prise d’origine et signe de `MPos`

À faire seulement si `$22=1` (homing activé) et si le fabricant autorise la
prise d’origine.

1. Onglet *Déplacement*, groupe *Origine / Déverrouillage / Zéro*.
2. Clique sur *Prise d’origine ($H)*, puis ne touche plus à rien jusqu’à la fin
   du cycle.
3. Attendu : la machine va chercher ses contacts, recule, puis s’arrête. L’état
   revient à *Au repos*.
4. **Point critique** : relève `MPos` juste après le `$H`. Dans GRBL 1.1,
   l'espace machine reste dans `[-course, 0]` : après la prise d'origine,
   `MPos` est proche de `0` côté contacts d'origine, décalé du recul `$27`
   (par défaut 1 mm), donc typiquement `-1.000` si les contacts sont du côté
   « zéro », ou proche de `-course` s'ils sont de l'autre côté (selon `$23`).
   **Il n'est jamais positif.** Note les trois valeurs.
   - Si toutes les valeurs de `MPos` sont dans `[-course, 0]`, la règle
     actuelle est confirmée (en phase D, un déplacement vers la zone de
     travail doit rester dans cet intervalle).
   - Si une valeur de `MPos` est **positive**, **arrête la procédure** et
     envoie une capture : le pré-vol suppose le mauvais espace machine et doit
     être corrigé avant tout job.
5. Si `$22=0`, ne lance pas `$H` : note *non homé* et passe à la phase D.

## Phase D — Premier déplacement demandé à la main

Machine homée ou non, broche arrêtée, outil dégagé.

1. Onglet *Déplacement*, *Déplacement par pas (un pas par clic)* : choisis un
   pas de **1 mm** et une avance lente (par exemple 200 mm/min).
2. Clique **une seule fois** sur `X+` (ou le bouton X correspondant).
3. Attendu : un déplacement de 1 mm, puis arrêt. `MPos` et `WPos` changent de
   1 mm sur X.
4. Note le signe de `MPos` sur X : s’il est devenu positif, applique le point
   critique de la phase C (arrêt et rapport).
5. Refais un pas sur `Y+`, puis sur `Z+` avec une course sûre (Z vers le haut).
6. Teste *Annuler le déplacement (0x85)* pendant un déplacement continu : le
   mouvement doit s’arrêter sans alarme.
7. Si un axe va dans le mauvais sens, **ne continue pas** : coupe
   l’alimentation et note l’axe et le sens.

## Phase E — Chaîne d’arrêt sur un mouvement lent

1. Lance un déplacement continu très lent (par exemple 100 mm/min) sur un axe
   dégagé.
2. Clique sur *Pause (!)* : le mouvement doit s’arrêter et l’état passer à
   *Hold*.
3. Clique sur *Reprendre* : le mouvement repart et se termine.
4. Relance un déplacement continu, puis clique sur *Arrêt (0x18)* (reset
   logiciel) **pendant** le mouvement. Attendu : le mouvement s’arrête
   et GRBL passe en **alarme 3** (« Reset pendant un mouvement ; la position
   est probablement perdue »). Le bandeau le dit en français. Clique sur
   *Déverrouiller ($X)* ; la position affichée peut être fausse. Si `$22=1`,
   refais une prise d’origine (`$H`) avant de continuer.
5. Vérifie ensuite que tu peux te reconnecter et relire `MPos` sans mouvement.
   Un reset donné quand la machine est **à l’arrêt** (état *Au repos*) ne
   déclenche pas d’alarme.

Ne teste l’arrêt d’urgence matériel que selon la procédure du fabricant, pas
comme un simple bouton de cette liste.

## Phase F — Zéro de travail, sans mouvement

1. Onglet *Déplacement*, groupe *Origine / Déverrouillage / Zéro*.
2. Clique sur *Zero X (G10 L20 P0 X0)*.
3. Attendu : `WPos` X passe à `0.000`, `MPos` X **ne change pas**, aucun
   mouvement. Le zéro s’applique au système de coordonnées de travail actif
   (supposé `G54`).
4. Refais la même vérification sur Y et Z, une commande à la fois.
5. Ne clique pas sur *Aller au zéro XY* dans cette première séance : c’est un
   vrai déplacement.

## Phase G — Ce qu’on ne fait pas encore

- Pas de programme G-code, pas de job FAO, pas de broche, pas de palpage, pas
  de macro.
- Un programme qui sélectionne `G55`–`G59` n’est accepté que si le pré-vol a
  pu lire l’état `$G` et les décalages `$#` correspondants. S’ils sont
  indisponibles, le programme est refusé : les bornes ne doivent jamais être
  vérifiées avec un décalage supposé.
- Pas de modification de `$$`, de `$22` ou des pas/mm dans cette séance.

## Rapport à renvoyer

- Port, débit, version GRBL :
- État à la connexion (Idle / Alarm, code) :
- `$20` `$21` `$22` `$23` :
- `$130` `$131` `$132` :
- `MPos` juste après `$H` :
- Signe de `MPos` après 1 mm vers la zone de travail :
- Sens des axes X / Y / Z au premier pas :
- Pause / Reprendre / Reset : OK ou anomalie :
- `WPos` remis à zéro, `MPos` inchangé : oui / non :
- Bruit, alarme, mouvement inattendu :
- Captures d’écran (statut, bandeau, réglages) :

Tant que ce rapport n’est pas vert, aucun job réel et aucune publication de
version ne sont lancés.
