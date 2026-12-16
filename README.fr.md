# say4win

*[English version](README.md)*

Lecture à voix haute du texte sélectionné sous Windows 11 par un raccourci global, à la
manière de la fonction « Énoncer la sélection » de macOS (Option+Échap).

On sélectionne un texte dans n'importe quelle application, on appuie sur
**Alt+Échap**, et say4win le lit. La langue est détectée phrase par phrase et la voix
change automatiquement quand le texte passe d'une langue à l'autre (français, anglais et
arabe tunisien par défaut). Un nouvel appui arrête la lecture.

> **État : phase de conception.** Aucune version publiée. La conception de la version 1
> est décrite dans [CONCEPTION.md](CONCEPTION.md).

## Confidentialité

say4win utilise le service de synthèse vocale en ligne de la fonction « Lecture à voix
haute » de Microsoft Edge, par la bibliothèque [`edge-tts`](https://github.com/rany2/edge-tts).
**Le texte à lire est envoyé à Microsoft.** Ce service n'est pas une API publique
documentée et peut changer ou cesser de fonctionner sans préavis. Ne pas utiliser say4win
sur un texte que vous n'avez pas le droit de partager.

## Fonctions prévues (version 1)

- Raccourci global (Alt+Échap par défaut, modifiable), nouvel appui pour arrêter.
- Détection automatique de la langue et changement de voix dans un texte multilingue.
- Choix des langues et d'une voix par langue.
- Icône dans la zone de notification : voix, langues, débit, lancement au démarrage.
- Interface en français et en anglais.
- Installation par utilisateur, sans droits administrateur.

## Licence

[MIT](LICENSE). Les bibliothèques tierces gardent leurs propres licences.
