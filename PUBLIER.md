# Publier les applications (une seule fois, gratuit)

Le but : que l'utilisateur final n'ait **rien à installer**. Les applications autonomes (avec le navigateur Chromium embarqué) doivent être construites sur chaque système (Windows, macOS, Linux). Le fichier `.github/workflows/build.yml` le fait automatiquement et gratuitement avec GitHub Actions.

## Étapes

1. Créez un compte gratuit sur [github.com](https://github.com) puis un nouveau dépôt (par ex. `calculateur-lfbb`). Un dépôt **public** donne des minutes de construction illimitées.
2. Envoyez-y tous les fichiers de ce dossier (bouton « Add file » → « Upload files », en conservant le dossier `.github`).
3. Remplacez `<Votre nom ou pseudo>` dans `LICENSE`.
4. Onglet **Actions** → « Construire les applications » → **Run workflow** pour un essai : au bout de quelques minutes, trois archives (Windows, macOS, Linux) sont disponibles dans les « Artifacts ».
5. Pour une publication officielle : onglet **Releases** → « Create a new release » → créez une étiquette `v1.0.0` et publiez. Le workflow se relance et joint automatiquement les trois `.zip` à la release.
6. Partagez le lien de la release : l'utilisateur télécharge le `.zip` de son système, le décompresse et double-clique.

## À savoir

- Première construction : vérifiez chaque archive sur le système concerné avant de la diffuser (le workflow n'a pas pu être testé depuis l'environnement où il a été rédigé).
- Le workflow macOS construit pour les Mac à processeur Apple (M1 et suivants). Un Mac Intel demande une construction supplémentaire.
- Sans signature numérique (certificat payant), Windows SmartScreen et macOS Gatekeeper affichent un avertissement au premier lancement ; le `LISEZ-MOI.md` explique comment le contourner.
- Avant une large diffusion, validez avec la LFBB la lecture automatisée de ses pages.

## Construire soi-même (sans GitHub)

```
pip install -r requirements-build.txt
python build.py
```
L'archive est créée dans `dist/` pour le système sur lequel vous exécutez la commande.
