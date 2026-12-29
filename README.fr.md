# say4win

*[English version](README.md)*

Lecture à voix haute du texte sélectionné sous Windows 11 par un raccourci global, à la
manière de la fonction « Énoncer la sélection » de macOS (Option+Échap).

On sélectionne un texte dans n'importe quelle application, on appuie sur **Alt+Échap**, et
say4win le lit. La langue est détectée phrase par phrase et la voix change
automatiquement quand le texte passe d'une langue à l'autre (français, anglais et arabe
tunisien par défaut). Un nouvel appui arrête la lecture.

## Installation

1. Télécharger l'installateur depuis la
   [dernière version](https://github.com/BechirZalila/say4win/releases/latest) :
   `say4win-X.Y.Z-setup.exe` pour un PC Intel ou AMD, `say4win-X.Y.Z-setup-arm64.exe` pour
   un PC Windows ARM (Snapdragon par exemple). Sur un PC ARM, l'installateur Intel
   fonctionne aussi, par émulation.
2. Le lancer. L'installation se fait pour votre seul compte, dans
   `%LOCALAPPDATA%\Programs\say4win`, sans droits administrateur. L'assistant suit la
   langue de Windows (français ou anglais), affiche la
   [politique de confidentialité](PRIVACY.md) et propose trois options : lancer say4win au
   démarrage de Windows, un raccourci dans le menu Démarrer, et la recherche automatique
   des mises à jour.

L'installateur et le programme **ne sont pas encore signés** : Windows SmartScreen peut
afficher « Windows a protégé votre ordinateur ». Cliquer sur **Informations
complémentaires**, puis **Exécuter quand même**. Certains antivirus peuvent aussi demander
une confirmation. La signature est prévue pour une prochaine version (voir
[Politique de signature](#politique-de-signature-code-signing-policy)).

Configuration requise : Windows 11 (64 bits, Intel/AMD ou ARM64) et une connexion à
Internet. La version ARM64 est construite et testée dans la CI GitHub (installation et
désinstallation réelles sur un Windows ARM), mais pas encore sur un PC ARM physique : le
raccourci, l'icône et le son n'y sont pas vérifiés.

## Utilisation

- Sélectionner un texte, appuyer sur **Alt+Échap** : say4win le lit. Un nouvel appui
  l'arrête.
- Pendant la lecture, un petit panneau apparaît en bas de l'écran, avec les boutons
  **Pause** et **Arrêt**. Il ne prend jamais le focus à votre application ; on le déplace
  en le faisant glisser, et sa position est mémorisée.
- Le menu de l'icône de la zone de notification donne accès :
  - à la ligne d'état (prêt, lecture, erreur) et au raccourci courant ;
  - à **Lire le presse-papiers** et **Arrêter la lecture** ;
  - aux **Voix** : une voix par langue active ;
  - aux **Langues actives** : les langues parmi lesquelles choisit la détection (12 au
    choix) ;
  - au **Débit** ;
  - à **Afficher le panneau de lecture** et **Lancer au démarrage de Windows** ;
  - aux **Mises à jour** (voir plus bas) ;
  - au fichier de paramètres, au dossier des journaux, à « À propos » et à « Quitter ».

### Paramètres

Les paramètres sont dans `%APPDATA%\say4win\parametres.json`, relu dès qu'il est
enregistré (menu, **Ouvrir le fichier de paramètres**). Une valeur invalide est remplacée
par sa valeur par défaut, avec une notification.

| Champ | Défaut | Rôle |
|---|---|---|
| `raccourci` | `"alt+esc"` | Raccourci : modificateurs `ctrl`, `alt`, `shift`, `win` et une touche (`a`-`z`, `0`-`9`, `f1`-`f24`, `space`, `esc`, `enter`, `tab`, `insert`, `delete`, `home`, `end`, `pageup`, `pagedown`, `pause`), par exemple `"ctrl+alt+r"` |
| `langues` | `["fr", "en", "ar"]` | Langues actives (codes ISO 639-1) |
| `voix` | Denise, Aria, Reem | Voix par langue, par exemple `"en": "en-GB-SoniaNeural"` |
| `debit` | `"+0%"` | Débit, de `"-50%"` à `"+100%"` |
| `demarrage_auto` | `true` | Lancement au démarrage de Windows |
| `interface` | `"auto"` | Langue de l'interface : `auto` (langue de Windows), `fr` ou `en` |
| `panneau` | `true` | Affichage du panneau de lecture |
| `panneau_position` | `null` | Position du panneau, enregistrée quand on le déplace |
| `mises_a_jour` | `true` | Recherche automatique des mises à jour |

### Mises à jour

say4win consulte les versions publiées de ce dépôt sur GitHub 30 secondes après son
lancement, puis une fois par jour. Quand une nouvelle version sort, une notification
apparaît et le menu propose **Installer la version X**. Un clic sur l'une ou l'autre télécharge
l'installateur (une fenêtre montre la progression et permet d'annuler), vérifie son
empreinte SHA-256, ferme say4win, installe la nouvelle version et la relance. Rien n'est installé sans ce clic. La recherche automatique se désactive
dans **Mises à jour**, **Rechercher automatiquement** ; **Rechercher maintenant** reste
disponible.

### Désinstallation

Paramètres de Windows, **Applications**, **Applications installées**, say4win,
**Désinstaller**. Le programme, son raccourci, son lancement au démarrage et ses journaux
sont supprimés ; une question propose de supprimer aussi vos paramètres.

## Confidentialité

Tous les détails dans la [politique de confidentialité](PRIVACY.md).

- say4win utilise le service de synthèse vocale en ligne de la fonction « Lecture à voix
  haute » de Microsoft Edge, par la bibliothèque
  [`edge-tts`](https://github.com/rany2/edge-tts). **Le texte à lire est envoyé à
  Microsoft.** Ne pas utiliser say4win sur un texte que vous n'avez pas le droit de
  partager.
- La recherche des mises à jour contacte `api.github.com`, qui voit votre adresse IP. Elle
  peut être désactivée (voir plus haut).
- Le texte lu n'est jamais écrit dans les journaux (`%LOCALAPPDATA%\say4win\logs`) : seuls
  sa longueur, les langues détectées, des durées et le nom de classe de la fenêtre y
  figurent.
- La sélection est capturée par le presse-papiers, dont le contenu précédent est restauré
  aussitôt. Si l'historique du presse-papiers de Windows (Win+V) est activé, le texte lu
  peut y apparaître.

## Limites

- **En ligne uniquement.** Sans réseau, say4win affiche une notification et ne lit rien.
  Le service de Microsoft n'est pas une API publique documentée : il peut changer ou
  cesser de fonctionner sans préavis.
- La sélection est copiée par Ctrl+C (Ctrl+Maj+C dans les terminaux). Les applications qui
  empêchent la copie, ou l'absence de sélection, donnent « Aucun texte sélectionné » ;
  **Lire le presse-papiers** est alors une alternative.
- La détection de langue est plus sûre sur des phrases entières ; un fragment court dont la
  langue est incertaine garde celle de la phrase précédente.
- Windows 11 uniquement (Intel/AMD et ARM64). Non signé (voir Installation).

## Politique de signature (Code signing policy)

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

(Signature gratuite fournie par SignPath.io, certificat de la SignPath Foundation.)

État : la demande auprès de SignPath Foundation est en préparation. Tant qu'elle n'est pas
acceptée, les versions publiées (0.1.0 à 0.1.3) ne sont pas signées. Ensuite, `say4win.exe`
et l'installateur de chaque version sont signés.

- Auteurs et relecteurs : [membres du dépôt](https://github.com/BechirZalila/say4win/graphs/contributors),
  aujourd'hui [Bechir Zalila](https://github.com/BechirZalila). Les contributions
  extérieures sont relues avant d'être intégrées.
- Approbateur : [Bechir Zalila](https://github.com/BechirZalila), propriétaire du dépôt,
  qui approuve à la main chaque demande de signature.
- Seuls les binaires construits à partir de ce dépôt par GitHub Actions, sur des machines
  hébergées par GitHub, sont signés. Les bibliothèques tierces livrées avec say4win
  (Python et ses paquets) ne sont pas signées par ce projet.
- Confidentialité : voir la [politique de confidentialité](PRIVACY.md). say4win envoie le
  texte à lire au service de synthèse vocale de Microsoft, et interroge GitHub pour les
  mises à jour, sauf si vous le désactivez.

## Développement

Python 3.12 est nécessaire.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest          # sans réseau ni carte son
.venv\Scripts\python -m say4win         # lancement depuis les sources
.venv\Scripts\python -m say4win --diagnostic
```

Le programme empaqueté (PyInstaller, mode dossier) et l'installateur (Inno Setup) sont
construits seulement par GitHub Actions, voir `.github/workflows/tests.yml` et
`installer/`. La conception est décrite dans [CONCEPTION.md](CONCEPTION.md) et
l'avancement dans [PLAN.md](PLAN.md).

## Licence

[MIT](LICENSE). Les composants tiers gardent leurs propres licences, listées dans le
dossier `licenses` de l'installation. `edge-tts` et `pystray` (LGPL-3.0) sont livrés sous
forme de fichiers Python dans `_internal`, donc remplaçables.
