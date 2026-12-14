# Météo — application Flet

Application météo en français pour ordinateur et Android. Elle utilise les services publics d’Open-Meteo pour le géocodage et les prévisions, et `ipwho.is` pour proposer une localisation approximative par adresse IP. Aucune clé API n’est nécessaire.

## Tester sur PC Windows

Avec Python 3.12 (Python 3.14 peut être trop récent pour certaines dépendances/outils Flet) :

```powershell
cd C:\Users\Edmon\Desktop\meteo_flet
py -m pip install flet==0.28.3 certifi
cd src
py main.py
```

Pour un environnement où le lanceur `py` ne sélectionne pas Python 3.12, utilisez explicitement `py -3.12 -m pip install flet==0.28.3 certifi`, puis `py -3.12 main.py` depuis `src`.

## Tester sur téléphone avec Flet

1. Installez l’application **Flet** depuis le Google Play Store.
2. Depuis le dossier du projet, lancez `flet run --android src`.
3. Scannez le QR code affiché avec Flet sur le téléphone. Le téléphone et l’ordinateur doivent pouvoir communiquer sur le réseau.

## Générer l’APK avec GitHub Actions

1. Créez un dépôt GitHub et ajoutez-y le contenu de `meteo_flet`.
2. Envoyez la branche `main` (`git push origin main`) ou lancez manuellement le workflow **Construire l’APK Android** depuis l’onglet **Actions**.
3. Une fois le workflow terminé, ouvrez son exécution puis téléchargez l’artefact `meteo-apk`.
4. Décompressez l’artefact si nécessaire, transférez l’APK sur le téléphone et ouvrez-le.
5. Si Android le demande, autorisez temporairement l’installation d’applications provenant de cette source, puis confirmez l’installation.

## Utilisation

Saisissez une ville et choisissez une suggestion, ou validez la recherche pour sélectionner le premier résultat. Le bouton de localisation estime votre position à partir de l’adresse IP : elle peut être imprécise et nécessite Internet. Ajoutez des villes aux favoris avec l’étoile; vos favoris, le thème et la dernière ville sont conservés dans le stockage client Flet. Les alertes, les températures horaires des prochaines 24 heures et les prévisions quotidiennes sont présentées sous la météo actuelle.

Les prévisions dépendent de la disponibilité des services Open-Meteo et de la connexion Internet. Les alertes affichées sont indicatives et ne remplacent pas les consignes officielles de sécurité.
