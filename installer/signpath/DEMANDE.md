# Demande de signature à SignPath Foundation

Dossier préparé à l'étape 10 de `PLAN.md` (CONCEPTION.md, 6.3). La demande est **déposée
par l'auteur lui-même**, quand say4win aura un peu d'usage : le formulaire exige une
« Reputation » (preuves d'usage).

État des exigences de la fondation (https://signpath.org/terms), relevé le 16 décembre
2026 :

| Exigence | Où |
|---|---|
| Licence OSI, pas de code propriétaire | `LICENSE` (MIT) ; dépendances libres (`installer/outils.py` copie leurs licences) |
| Déjà publié sous la forme à signer | Release v0.1.1 (installateur avec la page de confidentialité ; v0.1.0 ne l'avait pas) |
| Fonctions décrites sur la page de téléchargement | `README.md` |
| Page « Code signing policy » avec la mention SignPath, les rôles | Section du `README.md` (et `README.fr.md`) ; à ajouter aussi aux notes des Releases signées |
| Politique de confidentialité, montrée à l'installation, désactivable | `PRIVACY.md` ; page de l'assistant (`installer/confidentialite.*.txt`) ; option et menu « Mises à jour » |
| Désinstallation | Inno Setup, désinstallation propre (étape 7) |
| Nom et version du produit identiques | `say4win.spec` et `say4win.iss` ; imposés par `application.xml` et `installateur.xml` |
| Construction vérifiable depuis les sources, machines hébergées par GitHub | Job `construction` de `.github/workflows/tests.yml`, `windows-latest` |
| Approbation manuelle de chaque signature | Politique de signature SignPath avec approbateur (voir plus bas) |
| MFA pour toute l'équipe | **À vérifier par l'auteur** : GitHub et le compte SignPath |

## 1. Formulaire (https://signpath.org/apply)

Le formulaire est un module HubSpot ; un reCAPTCHA et deux cases d'acceptation (code de
conduite, stockage des données) sont à remplir par l'auteur. Réponses proposées, en
anglais :

- **Project Name** : `say4win`
- **Repository URL** : `https://github.com/BechirZalila/say4win`
- **Homepage URL** : `https://github.com/BechirZalila/say4win`
- **Download URL** : `https://github.com/BechirZalila/say4win/releases` (la page doit
  mentionner SignPath : la section « Code signing policy » du README est affichée sur la
  page du dépôt ; ajouter un lien vers elle dans les notes de la prochaine Release)
- **Privacy Policy URL** : `https://github.com/BechirZalila/say4win/blob/main/PRIVACY.md`
- **Wikipedia URL** : vide
- **Tagline** : `Read the selected text aloud on Windows 11 with a global shortcut, switching voices between languages.`
- **Category** : la plus proche d'« Accessibility » ou « Utilities » dans la liste
- **Description** : `say4win is a small Windows 11 tray application that reads the selected text aloud when you press a global shortcut, like the "Speak selection" feature of macOS. It detects the language sentence by sentence and switches voice accordingly, which makes it useful for multilingual readers and for accessibility. It uses Microsoft's online neural voices through the open source edge-tts library, and is built and released from source by GitHub Actions.`
- **Reputation** : à compléter le jour du dépôt avec des chiffres réels : téléchargements
  des Releases (`gh api repos/BechirZalila/say4win/releases --jq '.[].assets[] | .name + " " + (.download_count|tostring)'`),
  étoiles et forks, éventuels articles ou annonces. Dire honnêtement que le projet est
  récent.
- **Maintainer Type** : individu (« Individual »)
- **Build System** : GitHub Actions
- **First Name / Last Name / Email** : ceux de l'auteur (adresse qui recevra le compte
  SignPath)
- **Company Name** : vide, ou l'employeur si le projet en dépend
- **Primary Discovery Channel** : selon le cas

## 2. Après acceptation, dans SignPath

1. Activer la MFA sur le compte SignPath.
2. Organisation : ajouter le système de construction de confiance prédéfini
   **GitHub.com** et le lier au projet.
3. Projet (slug par exemple `say4win`), avec deux configurations d'artefacts dont les
   slugs sont imposés par la CI :
   - `application` : contenu de `installer/signpath/application.xml` ;
   - `installateur` : contenu de `installer/signpath/installateur.xml`.

   Les vérifier dans l'éditeur de SignPath (syntaxe des restrictions de métadonnées) et
   ajuster au besoin, en gardant les slugs.
4. Politique de signature « release-signing » avec la fondation comme certificat,
   **approbation manuelle** par l'auteur, origine limitée au dépôt et aux étiquettes
   `v*`.
5. Un utilisateur (ou jeton) avec le droit de soumettre des demandes : créer un jeton
   d'API.

## 3. Après acceptation, dans GitHub (paramètres du dépôt)

Variables (Settings, Secrets and variables, Actions, Variables) :

- `SIGNPATH_ORGANIZATION_ID` : identifiant de l'organisation SignPath ;
- `SIGNPATH_PROJECT_SLUG` : slug du projet ;
- `SIGNPATH_SIGNING_POLICY_SLUG` : slug de la politique (ex. `release-signing`).

Secret : `SIGNPATH_API_TOKEN`.

Tant que `SIGNPATH_ORGANIZATION_ID` est vide, la CI publie sans signer, comme pour 0.1.0.

## 4. Première publication signée

1. Mettre à jour la section « Code signing policy » des README (état : signé) et l'avis
   SmartScreen de l'installation.
2. Étiquette `vX.Y.Z` (avec accord explicite) : la CI soumet `say4win.exe`, attend
   l'approbation (jusqu'à une heure), construit l'installateur avec l'exe signé, soumet
   l'installateur, attend la seconde approbation, recalcule l'empreinte, teste
   l'installation et publie.
3. Vérifier : `Get-AuthenticodeSignature` sur l'exe installé et sur l'installateur
   téléchargé (`Valid`, émetteur SignPath Foundation).
4. Piste ensuite : vérifier aussi la signature de l'installateur dans
   `mises_a_jour.telecharger`, en plus de l'empreinte.
