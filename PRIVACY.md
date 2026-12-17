# Privacy policy

*Version française plus bas.*

say4win runs on your computer and has no account, no telemetry and no advertising. It
connects to two online services, described below. Nothing else leaves your computer.

## Text to speech (Microsoft)

When **you** ask say4win to read (shortcut, or **Read the clipboard** in the tray menu),
the text is sent to the online text-to-speech service behind Microsoft Edge's "Read
aloud" feature, which returns the audio. This is how say4win speaks: there is no offline
voice. Microsoft receives the text, your IP address and the chosen voice, under
[Microsoft's privacy statement](https://privacy.microsoft.com/privacystatement). Nothing
is sent when you do not ask for a reading. Do not use say4win on text you are not allowed
to share.

## Update checks (GitHub)

30 seconds after it starts, then once a day, say4win asks
`api.github.com` for the latest release of
[this repository](https://github.com/BechirZalila/say4win). GitHub receives your IP
address and the say4win version (in the User-Agent), under
[GitHub's privacy statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement).
No other data is sent. Turn it off with the **Check for updates automatically** option of
the installer, or later in the tray menu, **Updates**, **Check automatically** (setting
`mises_a_jour` in `%APPDATA%\say4win\parametres.json`). **Check now** contacts GitHub only
when you click it. An update is downloaded and installed only when you click **Install
version X**.

## On your computer

- Settings: `%APPDATA%\say4win\parametres.json`. Voice list cache:
  `%APPDATA%\say4win\voix.json`.
- Logs: `%LOCALAPPDATA%\say4win\logs`. They never contain the text being read, only its
  length, the detected languages, timings and the technical class name of the window it
  was copied from (for example `AcrobatSDIWindow`, never the window title).
- The selection is captured through the clipboard; its previous content is restored right
  after. If the Windows clipboard history (Win+V) is on, the text you had read may appear
  in it.
- Uninstalling removes the program and the logs, and offers to delete the settings.

---

# Politique de confidentialité

say4win fonctionne sur votre ordinateur, sans compte, sans télémesure et sans publicité.
Il se connecte à deux services en ligne, décrits ci-dessous. Rien d'autre ne quitte
votre ordinateur.

## Synthèse vocale (Microsoft)

Quand **vous** demandez une lecture (raccourci, ou **Lire le presse-papiers** dans le
menu de l'icône), le texte est envoyé au service de synthèse vocale en ligne de la
fonction « Lecture à voix haute » de Microsoft Edge, qui renvoie le son. C'est ainsi que
say4win parle : il n'y a pas de voix hors ligne. Microsoft reçoit le texte, votre adresse
IP et la voix choisie, selon la
[déclaration de confidentialité de Microsoft](https://privacy.microsoft.com/fr-fr/privacystatement).
Rien n'est envoyé sans demande de lecture. Ne pas utiliser say4win sur un texte que vous
n'avez pas le droit de partager.

## Recherche des mises à jour (GitHub)

30 secondes après son lancement, puis une fois par jour, say4win demande à
`api.github.com` la dernière version publiée de
[ce dépôt](https://github.com/BechirZalila/say4win). GitHub reçoit votre adresse IP et la
version de say4win (dans le User-Agent), selon la
[déclaration de confidentialité de GitHub](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement).
Aucune autre donnée n'est envoyée. Pour la désactiver : option **Rechercher les mises à
jour automatiquement** de l'installateur, ou plus tard menu de l'icône, **Mises à jour**,
**Rechercher automatiquement** (paramètre `mises_a_jour` de
`%APPDATA%\say4win\parametres.json`). **Rechercher maintenant** ne contacte GitHub que sur
votre clic. Une mise à jour n'est téléchargée et installée que sur un clic sur
**Installer la version X**.

## Sur votre ordinateur

- Paramètres : `%APPDATA%\say4win\parametres.json`. Liste des voix en cache :
  `%APPDATA%\say4win\voix.json`.
- Journaux : `%LOCALAPPDATA%\say4win\logs`. Ils ne contiennent jamais le texte lu,
  seulement sa longueur, les langues détectées, des durées et le nom technique de la
  classe de la fenêtre d'où il a été copié (par exemple `AcrobatSDIWindow`, jamais le
  titre de la fenêtre).
- La sélection est capturée par le presse-papiers, dont le contenu précédent est restauré
  aussitôt. Si l'historique du presse-papiers de Windows (Win+V) est activé, le texte lu
  peut y apparaître.
- La désinstallation supprime le programme et les journaux, et propose de supprimer les
  paramètres.
