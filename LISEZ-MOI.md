# Calculateur de moyenne LFBB

Outil **gratuit et non officiel** pour calculer les moyennes de **montée** et de **descente** d'un joueur de badminton de la LFBB, simuler des résultats et se situer par rapport aux paliers de classement.

## Utilisation (rien à installer)

1. Téléchargez le fichier correspondant à votre ordinateur (`Calculateur-LFBB-windows-…zip`, `…-macos-…zip` ou `…-linux-…zip`).
2. **Décompressez-le** (Windows : clic droit → « Extraire tout »).
3. Ouvrez le dossier `Calculateur-LFBB` et **double-cliquez sur `Calculateur-LFBB`** (`Calculateur-LFBB.exe` sous Windows).
4. La page s'ouvre dans votre navigateur. Laissez la fenêtre noire ouverte pendant l'utilisation ; fermez-la pour arrêter.

**Premier lancement** : votre système peut afficher un avertissement car l'application n'est pas signée numériquement.
- Windows : « Informations complémentaires » → « Exécuter quand même ».
- macOS : clic droit sur `Calculateur-LFBB` → « Ouvrir » → « Ouvrir ». Si le système bloque encore l'application : Réglages Système → Confidentialité et sécurité → « Ouvrir quand même ».
- Linux : si besoin, rendez le fichier exécutable (`chmod +x Calculateur-LFBB`).

## Dans la page

1. Collez le lien du profil du joueur (`https://lfbb.tournamentsoftware.com/player-profile/…`) ou son numéro d'affiliation, puis **Rechercher**. Le lien est plus fiable et plus rapide que le numéro.
2. Cliquez sur **Charger ses points** sous la discipline voulue.
3. Modifiez, réordonnez (glisser-déposer) ou ajoutez des valeurs pour simuler d'autres résultats, puis **Calculer**.
4. Le panneau de droite situe les moyennes par rapport aux paliers de montée (bleu) et de descente (violet), en tenant compte du classement officiel du joueur dans la catégorie sélectionnée.
5. Le panneau de gauche liste les matchs du joueur ; le trait bleu marque le 20ᵉ match retenu pour la montée.

Vous pouvez aussi saisir les points à la main, sans recherche : séparez les valeurs par des points-virgules (`942; 797; 652; 0; 0(x)`).

**Défaites exclues** : pour la moyenne de descente, une défaite (0) peut être exclue. Cliquez sur le bouton de la case ou écrivez `0(x)` dans le champ de saisie.

**Mode clair / foncé** : le bouton en haut à droite bascule entre les deux ; votre choix est mémorisé.

### Favoris et historique
- Deux icônes se trouvent à droite de la barre de recherche : l'étoile ouvre la liste des **favoris**, l'horloge celle de l'**historique** (30 derniers joueurs). Un clic ailleurs, un nouveau clic sur l'icône ou la touche Échap referme la liste.
- Cliquez sur une entrée pour recharger le joueur ; son numéro d'affiliation s'affiche alors dans la barre de recherche.
- Cliquez sur l'étoile à côté du nom d'un joueur pour le mettre en favori ; recliquez pour le retirer.
- Ces listes sont enregistrées sur votre ordinateur (fichier `preferences.json` dans le dossier `.calculateur-lfbb`, avec une copie dans le navigateur). « Effacer l'historique » conserve les favoris.

### Points d'une victoire (simple, double, mixte)
Sous le tableau des paliers, le bloc « Points d'une victoire » reprend les points attribués selon le classement de l'adversaire (1 : 2831 … 12 : 50).
- **Simple** : choisissez le classement de l'adversaire (liste ou clic dans le tableau), puis « Ajouter au calcul ».
- **Double / mixte** : indiquez le classement des **deux** adversaires, dans les listes ou en cliquant successivement sur deux lignes du tableau. Chaque joueur de la paire victorieuse reçoit la **moyenne** des deux valeurs, **arrondie à l'unité** si elle n'est pas entière (ex. 452 et 313 → 382,5 → 383).
- Le calcul accepte 20 matchs au maximum : au-delà, un message d'erreur demande d'en retirer un avant d'en ajouter un autre.
- Cliquez ensuite sur **Calculer**.

## Règles de calcul

- Seuls les matchs **valides** comptent. Un match sans points ou marqué « Ce résultat n'est pas pris en compte » est ignoré (il n'est **pas** compté comme un 0).
- Les matchs affichés sont ceux que la LFBB liste dans l'onglet « Classement » du profil. On retient les 20 plus récents.
- **Ordre des matchs** : date décroissante. Un même jour, pour les interclubs, les défaites valides passent d'abord, puis les victoires par points décroissants ; les tournois gardent l'ordre affiché par la LFBB.

### Moyenne de montée
Les défaites valides (0 point) sont toujours comptées ; on retire une à une les victoires les plus faibles et on garde la meilleure moyenne. Diviseur minimum : 7.

### Moyenne de descente
Même principe, sans diviseur minimum, mais les défaites contre un adversaire de classement supérieur sont **exclues** et remplacées par des matchs plus anciens pour compléter les 20 matchs.

### Montée et descente de classement
- Un joueur **monte** quand sa moyenne de montée atteint le palier de montée du classement visé.
- Un joueur **descend** quand sa moyenne de montée est inférieure au palier de son classement **et** que sa moyenne de descente est inférieure ou égale au palier de descente du classement concerné.
- La descente est limitée à 2 classements d'écart avec la meilleure autre catégorie du joueur.

Résultats **indicatifs** : seul le classement publié par la LFBB fait foi.

## Désinstallation

Avant de supprimer ou de remplacer le dossier du calculateur (mise à jour), fermez le calculateur et son navigateur.

## Données et confidentialité

- Tout s'exécute sur votre ordinateur ; les pages ne sont lues que sur le site de la LFBB, quand vous lancez une recherche.
- Un cache de 30 minutes est conservé dans le dossier `.calculateur-lfbb` de votre dossier personnel. Cochez « Données fraîches » pour forcer un rechargement, ou cliquez sur **Vider le cache** (les favoris et l'historique ne sont pas effacés).
- Merci de ne pas utiliser l'outil pour des lectures massives. Les données des joueurs restent soumises aux règles de la LFBB et au RGPD : ne les republiez pas sans autorisation.

## Problèmes fréquents

| Problème | Solution |
|---|---|
| Rien ne s'ouvre | Ouvrez l'adresse affichée dans la fenêtre noire (en général http://127.0.0.1:5000). |
| Résultat ancien ou étrange | Cochez « Données fraîches » (ou **Vider le cache**) et relancez la recherche. |
| Favoris/historique absents après une mise à jour | Ils sont dans `.calculateur-lfbb/preferences.json` : ne supprimez que le sous-dossier `cache`. |
| « Navigateur indisponible » | Installez Google Chrome ou Microsoft Edge puis relancez l'application. |
| Le port 5000 est occupé | L'application utilise automatiquement le port suivant ; suivez l'adresse affichée. |

L'outil est indépendant de la LFBB et de Tournament Software. Licence MIT (voir `LICENSE`).

---

*Pour les développeurs : voir `PUBLIER.md` (construction des applications) ; les scripts `LANCER_*` permettent de lancer le projet depuis les sources avec Python 3.9+.*
