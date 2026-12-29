# say4win : document de conception (version 1)

Statut : **validé**, décisions du 16 décembre 2026 reportées (section 10).

Cible : **Windows 11** uniquement, sur processeur Intel/AMD (x64) et ARM64 (depuis 0.1.3).

## 1. Objectif

Reproduire sous Windows la lecture vocale du texte sélectionné de macOS (Option+Échap) :
on sélectionne un texte dans n'importe quelle application, on appuie sur un raccourci
global, et le texte est lu à voix haute. La langue est détectée automatiquement et la voix
change quand le texte passe d'une langue à l'autre. Un second appui arrête la lecture.

La synthèse utilise le service de lecture à voix haute de Microsoft Edge par la
bibliothèque `edge-tts`.

## 2. Périmètre de la version 1

### Dans la version 1

| Fonction | Détail |
|---|---|
| Raccourci global | Un raccourci configurable lance la lecture de la sélection ; un nouvel appui pendant la lecture l'arrête. |
| Capture de la sélection | Par simulation de copie, avec sauvegarde et restauration du presse-papiers (section 4.2). |
| Détection de langue | Par phrase, restreinte aux langues activées par l'utilisateur (section 4.3). |
| Changement de voix | Une voix par langue ; les phrases consécutives de même langue sont lues d'un seul tenant. |
| Lecture | Segment par segment, le segment suivant étant synthétisé pendant la lecture du précédent. |
| Icône de la zone de notification | Menu : état, choix de la voix par langue, débit, langues actives, lancement au démarrage, ouvrir les paramètres, quitter. |
| Paramètres | Fichier JSON dans `%APPDATA%\say4win\`, relu à chaud après modification depuis le menu. |
| Lancement au démarrage | Clé `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, sans droits administrateur. |
| Instance unique | Un mutex nommé empêche deux instances concurrentes. |
| Notifications | Notification Windows en cas d'échec (pas de réseau, sélection vide, voix inconnue). |
| Interface bilingue | Menus, notifications et installateur en français et en anglais, selon la langue de Windows, modifiable dans les paramètres. |
| Installation | Assistant d'installation par utilisateur, sans droits administrateur (section 6). |
| Dépôt public | GitHub, licence MIT, README avec mention claire de l'envoi du texte à Microsoft. |
| Mises à jour | Recherche des nouvelles versions sur GitHub, installation au clic (section 6.4). |

### Hors version 1 (pistes pour la suite)

- Capture par UI Automation, sans passer par le presse-papiers.
- Repli hors ligne sur les voix OneCore de Windows quand le réseau manque.
- Fenêtre de paramètres complète (changement du raccourci à la souris, écoute d'essai des voix).
- Surlignage du passage lu, pause et reprise, lecture du presse-papiers sans sélection.
- Exécutable signé (voir section 6.3), prévu juste après la première publication.

## 3. Architecture

```
┌──────────────┐   appui    ┌─────────────┐  texte   ┌──────────────┐
│  Raccourci   │──────────► │  Capture    │────────► │ Segmentation │
│  (Win32)     │            │ sélection   │          │ + langue     │
└──────────────┘            └─────────────┘          └──────┬───────┘
       ▲                                                    │ segments (langue, texte)
       │ arrêt                                              ▼
┌──────┴───────┐  paramètres ┌─────────────┐  MP3    ┌──────────────┐
│ Icône + menu │◄──────────► │ Paramètres  │         │  Synthèse    │
│  (pystray)   │             │   (JSON)    │         │  edge-tts    │
└──────────────┘             └─────────────┘         └──────┬───────┘
                                                            │ file d'attente
                                                            ▼
                                                     ┌──────────────┐
                                                     │   Lecture    │
                                                     │   audio      │
                                                     └──────────────┘
```

### Fils d'exécution

- **Fil principal** : boucle de messages Win32 qui reçoit `WM_HOTKEY`.
- **Fil de l'icône** : boucle de `pystray`.
- **Fil asyncio** : synthèse `edge-tts` et pilotage de la lecture. Chaque lecture est une
  tâche annulable ; l'arrêt annule la tâche, vide la file et coupe le son.

Les fils communiquent par une file thread-safe (`asyncio.run_coroutine_threadsafe`).

### Modules

```
src/say4win/
  __main__.py      point d'entrée, instance unique, démarrage des fils
  hotkey.py        enregistrement du raccourci et boucle de messages
  selection.py     capture de la sélection par le presse-papiers
  langues.py       découpage en phrases, détection, regroupement
  synthese.py      appels edge-tts, file de segments, annulation
  lecture.py       décodage MP3 et sortie audio
  tray.py          icône et menu
  progression.py   fenêtre de progression de la mise à jour
  parametres.py    lecture, validation et écriture du JSON
  demarrage.py     clé Run du registre
  menu.py          modèle du menu, indépendant de pystray
  journaux.py      fichier journal tournant
  voix.py          liste des voix en cache
  i18n/            traductions (fr.json, en.json, t())
```

## 4. Conception détaillée

### 4.1 Raccourci global

- `RegisterHotKey` avec `MOD_NOREPEAT`, sur le fil principal.
- Si le raccourci est déjà pris par une autre application, notification et icône en état
  d'alerte ; l'utilisateur en choisit un autre dans le fichier de paramètres.
- Raccourci par défaut : **Alt+Échap**, l'équivalent direct de Option+Échap, modifiable dans
  les paramètres. Windows ne l'enregistre pas comme raccourci global : say4win peut le
  prendre, et remplace alors la fonction « passer à la fenêtre suivante » d'Alt+Échap tant
  qu'il tourne. Ctrl+Alt+Espace, d'abord retenu, était déjà pris par une autre application
  sur le poste de développement.

### 4.2 Capture de la sélection

Séquence :

1. Dès la réception du raccourci, si Alt ou Windows est encore tenu, envoyer une touche
   neutre (`vkE8`, comme AutoHotkey) : sinon l'application au premier plan, qui ne voit
   qu'un appui sur Alt seul (Échap est avalé par le raccourci), active sa barre de menu et
   le Ctrl+C simulé s'y perd. Puis attendre le relâchement des touches du raccourci (sinon
   Ctrl+C devient Ctrl+Alt+C).
2. Sauvegarder le contenu du presse-papiers (tous les formats simples) et relever
   `GetClipboardSequenceNumber`.
3. Envoyer la copie par `SendInput` : Ctrl+C, ou Ctrl+Shift+C si la fenêtre au premier plan
   est un terminal (classes `ConsoleWindowClass`, `CASCADIA_HOSTING_WINDOW_CLASS`, mintty),
   où Ctrl+C interromprait le programme.
4. Attendre le changement du numéro de séquence (délai maximal 400 ms).
5. Lire le texte Unicode, puis restaurer le contenu sauvegardé.
6. Sans changement du numéro de séquence : aucune sélection, notification discrète.

Le contenu restauré est marqué avec le format `ExcludeClipboardContentFromMonitorProcessing`
pour ne pas apparaître une deuxième fois dans l'historique du presse-papiers (Win+V).

Limite connue (décision du 16 décembre 2026) : la copie simulée est faite par l'application
au premier plan, qui ne pose pas ce marqueur. Si l'historique Win+V est activé, le texte lu
peut donc y apparaître. say4win ne peut pas l'en retirer en version 1.

Limite connue : une application lancée en administrateur ne reçoit pas les touches simulées
d'une application non élevée. Documentée dans le README, sans contournement en version 1.

### 4.3 Découpage et détection de langue

- Normalisation : espaces multiples réduites, retours à la ligne simples dans un paragraphe
  remplacés par des espaces (texte copié depuis un PDF).
- Découpage en phrases par expression régulière sur la ponctuation finale (`.`, `!`, `?`,
  `…`, `؟`, `。`) et les sauts de paragraphe.
- Détection par phrase avec **lingua-py** (`lingua-language-detector`), construite sur les
  seules langues activées, ce qui la rend plus rapide et plus fiable.
- Phrase de moins de 20 caractères ou détection peu sûre (confiance sous 0,5) : elle prend la
  langue de la phrase précédente, ou de la suivante en début de texte.
- Changer de langue par rapport à la phrase précédente demande une confiance d'au moins 0,8
  (décision du 16 décembre 2026) : avec 0,5, lingua faisait changer de voix des phrases
  françaises contenant un anglicisme (« Le meeting est à 10h. », anglais à 0,71). En
  contrepartie, une phrase étrangère courte et ambiguë garde la voix précédente.
- Exception (décision du 16 décembre 2026) : une phrase courte écrite dans un alphabet propre
  à une seule langue active (arabe, cyrillique, kana) garde cette langue. « شكرا. » dans un
  texte anglais est lu par la voix arabe, alors que « Voilà. » y reste lu en anglais.
- Texte fait uniquement de phrases courtes ou incertaines : la langue est détectée sur le
  texte entier, puis la langue de repli s'applique si la détection reste peu sûre.
- Les phrases consécutives de même langue forment un segment. Un segment dépasse rarement
  quelques centaines de caractères ; au-delà de 2000, il est coupé à une frontière de phrase.
- Le premier segment est limité à sa première phrase pour réduire l'attente avant le premier son.
- Les segments suivants grandissent progressivement : au plus deux fois la longueur du
  précédent, au moins 150 caractères, au plus 2000. La synthèse, environ trois fois plus
  rapide que la lecture, se termine ainsi avant la fin du segment précédent (sans cette
  règle, un reste de 1000 caractères laissait une vingtaine de secondes de silence).

Un mot étranger isolé dans une phrase ne fait pas changer de voix. C'est aussi le
comportement de macOS.

Langues activées par défaut et voix associées :

| Langue | Variante | Voix par défaut | Autre voix de la variante |
|---|---|---|---|
| Français | fr-FR | `fr-FR-DeniseNeural` | `fr-FR-HenriNeural` |
| Anglais | en-US | `en-US-AriaNeural` | `en-US-GuyNeural` |
| Arabe | ar-TN | `ar-TN-ReemNeural` | `ar-TN-HediNeural` |

L'utilisateur peut activer d'autres langues et choisir pour chacune n'importe quelle voix de
cette langue, toutes variantes régionales confondues (par exemple `fr-CA`, `en-GB`,
`ar-EG`), depuis le menu ou le fichier de paramètres.

Langue de repli quand rien n'est détecté : la première de la liste.

### 4.4 Synthèse

- `edge_tts.Communicate(texte, voix, rate=débit)` pour chaque segment, MP3 24 kHz mono.
- Au plus deux segments synthétisés d'avance, pour ne pas solliciter le service inutilement
  quand l'utilisateur arrête la lecture.
- Échec réseau : deux nouvelles tentatives (attente 0,5 s puis 1 s), puis notification.
  Après une coupure en cours de segment, la nouvelle tentative reprend après les octets déjà
  transmis : le début n'est pas répété.
- Débit réglable de -50 % à +100 % (réglage global en version 1).

### 4.5 Lecture audio

- Décodage MP3 en mémoire et sortie sur le périphérique par défaut avec **pyminiaudio**
  (licence MIT, roues précompilées pour Windows, pas de dépendance à ffmpeg).
- Lecture en flux : chaque segment est lu dès l'arrivée de son début (0,3 s de son décodé),
  sans attendre la fin de sa synthèse. Un fil de décodage par segment ; si le réseau prend du
  retard, du silence en attendant la suite. L'arrêt coupe le son immédiatement.
- Changement de sortie par défaut (écouteurs, écran HDMI, Bluetooth) pendant une lecture : le
  son continue sur la nouvelle sortie. Une sortie muette depuis une seconde est rouverte ;
  sans aucune sortie pendant 10 secondes, la lecture s'arrête avec une notification.

### 4.6 Icône et menu

```
say4win : prêt (Alt+Esc)            (ou : lecture en cours / erreur)
──────────────
Lire le presse-papiers
Arrêter la lecture
──────────────
Voix ▸        Français ▸   ● Denise   ○ Henri   ○ Vivienne (multilingue) …
              Anglais  ▸   ● Aria     ○ Guy     …
              …
Langues actives ▸  ☑ Français  ☑ Anglais  ☐ Arabe …
Débit ▸            ○ -25 %  ● normal  ○ +25 %  ○ +50 %
──────────────
☑ Lancer au démarrage de Windows
Ouvrir le fichier de paramètres
Ouvrir le dossier des journaux
──────────────
À propos
Quitter
```

Le menu propose « Lire le presse-papiers » et non « Lire la sélection » (décision du
16 décembre 2026) : au clic sur l'icône, la fenêtre qui contient la sélection n'est plus au
premier plan et la copie simulée ne l'atteindrait pas. Le raccourci reste le moyen de lire
la sélection.

La liste des voix vient de `edge_tts.list_voices()`, mise en cache dans `%APPDATA%\say4win\`
et rafraîchie une fois par semaine. Le menu ne propose par langue que les voix de cette
langue (une dizaine au plus), en commençant par la région principale.

Cette liste est incomplète : en décembre 2026, `fr-FR-DeniseNeural` et `fr-FR-HenriNeural`
n'y figurent plus mais fonctionnent toujours. La liste ne sert donc pas à refuser une voix
(seule la forme du nom est vérifiée, une voix inexistante est signalée à la synthèse), et
le menu ajoute la voix par défaut et la voix choisie de chaque langue même si elles en sont
absentes, ainsi que l'« autre voix de la variante » du tableau de la section 4.3 (Henri,
Guy, Hedi). Denise reste la voix française par défaut (décision du 16 décembre 2026).

### 4.6 bis Panneau de lecture

Ajout du 16 décembre 2026, demandé par l'utilisateur : sur un texte long, le délai avant le
premier son laissait croire que le raccourci n'avait pas marché, et la lecture ne pouvait
pas être mise en pause.

- Un petit panneau s'affiche dès l'appui sur le raccourci, au-dessus de toutes les
  fenêtres, sans prendre le focus (la fenêtre de travail reste active).
- Il montre une animation d'attente jusqu'au premier son, puis une animation de lecture.
- Contrôles : Pause/Reprendre et Arrêter. La pause joue du silence sans fermer la sortie
  audio ; la synthèse anticipée continue pendant la pause.
- Il apparaît en bas au centre de l'écran la première fois, se déplace à la souris, et sa
  position est mémorisée dans les paramètres (`panneau_position`).
- Il se ferme seul une seconde après la fin de la lecture, tout de suite après un arrêt
  ou si rien n'est sélectionné.
- Case « Afficher le panneau de lecture » dans le menu (champ `panneau`, vrai par défaut).
- Réalisé avec `tkinter` (bibliothèque standard), dans son propre fil.

### 4.7 Paramètres

`%APPDATA%\say4win\parametres.json` :

```json
{
  "version": 1,
  "raccourci": "alt+esc",
  "langues": ["fr", "en", "ar"],
  "voix": {"fr": "fr-FR-DeniseNeural", "en": "en-US-AriaNeural", "ar": "ar-TN-ReemNeural"},
  "debit": "+0%",
  "demarrage_auto": true,
  "interface": "auto",
  "panneau": true,
  "panneau_position": null,
  "mises_a_jour": true
}
```

`interface` vaut `auto` (langue de Windows : français si elle est française, anglais
sinon), `fr` ou `en`.

### 4.7 bis Traductions

Les textes de l'interface sont dans `src/say4win/i18n/fr.json` et `en.json`, accessibles
par une fonction `t("cle")`. Aucun texte affiché n'est écrit en dur dans le code. Inno
Setup gère nativement le français et l'anglais pour l'assistant d'installation.

- Valeurs invalides : valeur par défaut pour le champ fautif et notification, sans refuser
  de démarrer.
- Le fichier est surveillé : une modification à la main est prise en compte sans relancer
  l'application (y compris le changement de raccourci).
- La case « Lancer au démarrage » reflète l'état réel de la clé du registre, pas seulement
  le fichier.

### 4.8 Journaux

`%LOCALAPPDATA%\say4win\logs\say4win.log`, rotation à 1 Mo, trois fichiers. Le texte lu n'y
est **jamais** écrit, seulement sa longueur et les langues détectées.

## 5. Choix techniques

| Besoin | Choix | Licence |
|---|---|---|
| Langage | Python 3.12 | PSF |
| Synthèse | `edge-tts` | LGPL-3.0 |
| Détection de langue | `lingua-language-detector`, recompilé avec les seules langues du menu pour l'application empaquetée | Apache-2.0 |
| Lecture audio | `miniaudio` (pyminiaudio) | MIT |
| Icône | `pystray` + `Pillow` | LGPL-3.0, MIT-CMU |
| Win32 (raccourci, presse-papiers, registre) | `pywin32` | PSF |
| Notifications | API Win32 de `pystray` (`Icon.notify`) | celle de `pystray` |
| Empaquetage | PyInstaller (mode dossier), construit par la CI | GPL avec exception, sans effet sur l'app |
| Installateur | Inno Setup | licence libre propre |

Python est retenu parce que `edge-tts` est la bibliothèque de référence pour ce service ; un
portage C# existe mais il est moins suivi.

**Compatibilité MIT** : le code de say4win est sous MIT. Les dépendances LGPL (`edge-tts`,
`pystray`) sont distribuées telles quelles dans le dossier de l'application, en tant que
bibliothèques remplaçables, avec leurs licences dans `licenses/`. Le mode dossier de
PyInstaller (pas le fichier unique) facilite ce remplacement. Les licences sont à revérifier
au moment de la première publication.

## 6. Distribution

### 6.1 Dépôt

```
say4win/
  src/say4win/          code
  tests/                tests unitaires (découpage, détection, paramètres)
  installer/            construction (PyInstaller, lingua réduit), récupération de la
                        construction de la CI, script Inno Setup
  .github/workflows/    construction de l'installateur sur étiquette vX.Y.Z
  pyproject.toml
  LICENSE               MIT
  README.md             en anglais : usage, confidentialité, limites connues
  README.fr.md          version française du README
  CONCEPTION.md         ce document
```

### 6.2 Installateur

- Installation par utilisateur dans `%LOCALAPPDATA%\Programs\say4win`, sans droits
  administrateur.
- Pages de l'assistant : licence, confidentialité (texte envoyé à Microsoft, recherche
  des mises à jour sur GitHub, voir `PRIVACY.md`), dossier, options (« lancer au
  démarrage », « créer un raccourci dans le menu Démarrer », « rechercher les mises à jour
  automatiquement »), lancement à la fin. L'option des mises à jour décochée écrit
  `"mises_a_jour": false` dans les paramètres ; une mise à jour silencieuse la garde cochée
  pour ne pas défaire un choix fait depuis le menu.
- Désinstallation propre : programme, clé Run, et en option les paramètres.
- Construction automatique par GitHub Actions et publication dans les *Releases*.
- Deux architectures depuis 0.1.3, chacune construite sur son propre runner avec un Python
  natif (`windows-latest` pour Intel, `windows-11-arm` pour ARM64) : `say4win-X.Y.Z-setup.exe`
  (Intel, accepté aussi par Windows ARM, qui l'émule) et `say4win-X.Y.Z-setup-arm64.exe`
  (application ARM native, `ArchitecturesAllowed=arm64`). Le nom Intel ne change pas : les
  versions 0.1.0 à 0.1.2 prennent le fichier qui se termine par `-setup.exe` et ne doivent
  jamais tomber sur l'installateur ARM. La *Release* est créée une seule fois, par un job
  `publication` qui attend les deux constructions. Le même `AppId` sert aux deux.

### 6.3 Signature

Un exécutable non signé déclenche l'avertissement SmartScreen chez les autres
utilisateurs. La version 0.1.0 est publiée non signée, avec une note dans le README. La
signature est préparée à l'étape 10 de PLAN.md : SignPath Foundation signe gratuitement
les projets libres, depuis GitHub Actions ; l'auteur dépose lui-même la demande, qui
suppose un projet déjà publié et une réputation (usage constaté). Le certificat est celui
de la fondation, la réputation SmartScreen s'acquiert ensuite au fil des téléchargements.

- Seules les publications (étiquette `vX.Y.Z`) sont signées : `say4win.exe` d'abord, puis
  l'installateur construit avec l'exe signé ; chaque signature attend l'approbation
  manuelle de l'auteur dans SignPath (exigence de la fondation), la CI patiente jusqu'à
  une heure. Les poussées sur `main` restent non signées.
- Les étapes de signature restent inactives tant que les réglages SignPath (variables et
  secret du dépôt) ne sont pas définis : la publication non signée continue de marcher.
- Exigences de la fondation reprises dans le dépôt : section « Code signing policy » du
  README (rôles, mention de SignPath), `PRIVACY.md`, confidentialité montrée à
  l'installation avec moyen de désactiver la recherche des mises à jour, nom et version
  du produit identiques sur l'exe et l'installateur.
- Les bibliothèques tierces (DLL de Python, etc.) restent non signées, ce que les
  conditions autorisent.

### 6.4 Mises à jour

- Recherche au démarrage (après 30 secondes) puis toutes les 24 heures, par l'API publique
  de GitHub (`releases/latest` du dépôt), sans compte ni jeton. Désactivable : case
  « Rechercher les mises à jour » du menu (champ `mises_a_jour`, vrai par défaut) ; le
  README signale que GitHub voit alors l'adresse IP. L'entrée « Rechercher maintenant »
  reste disponible.
- Version plus récente que `__version__` : notification une seule fois par version, et
  entrée de menu « Installer la version X ». Un clic sur la notification a le même effet que
  l'entrée du menu, tant qu'aucune autre notification ne l'a remplacée (Windows ne dit pas
  laquelle a été cliquée).
- Au clic : arrêt de la lecture en cours, téléchargement de l'installateur de la
  *Release* dans `%TEMP%`, contrôle de son empreinte SHA-256 (fichier `.sha256` publié à
  côté par la CI), puis say4win libère son mutex, lance l'installateur en mode
  `/SILENT` (barre de progression visible) et se ferme. L'installateur attend la fin du
  processus, remplace les fichiers en gardant les tâches choisies à l'installation
  (sauf « Lancer au démarrage », laissé à l'état choisi depuis le menu) et relance say4win.
- Fichier choisi selon l'architecture du Python en cours (`platform.machine()` : une copie
  ARM native prend `-setup-arm64.exe`, une copie Intel, même émulée sous Windows ARM, prend
  `-setup.exe`). Une *Release* sans installateur ARM (0.1.0 à 0.1.2) donne à une copie ARM
  l'installateur Intel.
- Du clic à l'installateur, une fenêtre montre où en est la mise à jour : pourcentage et
  taille téléchargée avec un bouton « Annuler », puis « Installation » (sans annulation). Elle
  reste ouverte 2 secondes après le lancement de l'installateur, qui n'affiche sa propre barre
  qu'une fois say4win fermé. Si elle ne peut pas s'ouvrir, une notification la remplace.
- En cas d'échec (réseau, empreinte fausse, installateur bloqué), message dans la fenêtre et
  notification ; rien n'est installé.
- Application lancée sans installation (dossier `dist`, ou `python -m say4win`) :
  l'entrée ouvre la page de la *Release* au lieu d'installer.
- L'empreinte protège contre un fichier corrompu, pas contre un dépôt compromis ; la
  signature (6.3) complétera ce contrôle.

## 7. Risques

| Risque | Conséquence | Parade |
|---|---|---|
| Microsoft change le protocole du service | Plus aucune synthèse | Mise à jour d'`edge-tts` à chaque version ; message d'erreur explicite renvoyant aux mises à jour |
| Le service n'est pas une API publique documentée | Usage toléré mais sans garantie, possible blocage | Mention dans le README ; repli hors ligne en version 2 |
| Envoi du texte à Microsoft | Question de confidentialité | Mention en première page du README et dans « À propos » |
| Copie simulée mal reçue par certaines applications | Rien n'est lu | Notification « aucune sélection » ; UI Automation en version 2 |
| Raccourci déjà pris | Raccourci inactif | Détection à l'enregistrement et notification |
| Faux positifs de l'antivirus sur l'exécutable PyInstaller | Installation bloquée | Mode dossier, signature à terme |

## 8. Critères d'acceptation de la version 1

1. Dans Edge, Word, le Bloc-notes, un PDF ouvert dans Edge et Windows Terminal, sélectionner
   un paragraphe puis appuyer sur le raccourci le fait lire en moins d'une seconde et demie.
2. Un paragraphe mêlant une phrase française et une phrase anglaise est lu avec deux voix.
3. Un second appui coupe la lecture en moins de 200 ms.
4. Le presse-papiers contient après la lecture ce qu'il contenait avant.
5. Le choix d'une voix dans le menu s'applique à la lecture suivante et survit au redémarrage.
6. « Lancer au démarrage » fonctionne après une installation par l'assistant sur un compte
   sans droits administrateur.
7. Sans réseau, une notification explique l'échec ; l'application reste active.

## 9. Étapes de réalisation

1. **Prototype** : raccourci, capture, synthèse d'une seule voix, lecture, arrêt.
2. **Multilingue** : découpage, détection, voix par langue, tests unitaires.
3. **Icône et paramètres** : menu, JSON surveillé, clé Run, notifications, journaux.
4. **Distribution** : PyInstaller, Inno Setup, GitHub Actions, README, licences, première
   *Release*.

## 10. Décisions

| Question | Décision |
|---|---|
| Raccourci par défaut | Alt+Échap (décision du 16 décembre 2026, à la place de Ctrl+Alt+Espace, déjà pris sur le poste de développement) |
| Historique du presse-papiers | Seul le contenu restauré est exclu de Win+V ; le texte lu peut y apparaître (limite acceptée le 16 décembre 2026, section 4.2) |
| Seuil de changement de langue | Confiance 0,8 pour quitter la langue de la phrase précédente, 0,5 pour la première (16 décembre 2026, section 4.3) |
| Voix française absente de la liste publiée | Denise reste la voix par défaut ; la liste des voix ne sert pas à refuser une voix (16 décembre 2026, section 4.6) |
| Entrée de lecture du menu | « Lire le presse-papiers » à la place de « Lire la sélection » (16 décembre 2026, section 4.6) |
| Phrases courtes dans un autre alphabet | Gardent leur langue si l'alphabet est propre à une seule langue active (16 décembre 2026, section 4.3) |
| Langues et voix par défaut | fr-FR, en-US et ar-TN, langues et voix modifiables dans les paramètres |
| Nom | say4win (application et dépôt) |
| Segments progressifs | Taille doublée d'un segment à l'autre après la première phrase, pour éviter un long silence sur un texte long (16 décembre 2026, section 4.3) |
| Lecture en flux | Ajoutée après la version 0.1.3 pour réduire l'attente du premier son, dont la médiane était de 2,9 s ; prévue à l'origine hors version 1 (29 décembre 2026, sections 4.4 et 4.5) |
| Progression de la mise à jour | Fenêtre avec pourcentage et annulation, sur le modèle de bt_speaker, à la demande de l'utilisateur (29 décembre 2026, section 6.4) |
| Touche masque | Touche neutre envoyée tant qu'Alt est tenu, pour que la copie simulée ne se perde pas dans la barre de menu (16 décembre 2026, section 4.2) |
| Construction par la CI | L'application (puis l'installateur) est construite seulement par GitHub Actions ; le poste ne reçoit ni PyInstaller, ni maturin, ni Inno Setup. Contrôle manuel sur l'artefact téléchargé (16 décembre 2026, section 6.1) |
| lingua réduit | lingua recompilé depuis lingua-rs avec les 12 langues du menu : application de 91 Mo au lieu de 339 Mo (16 décembre 2026, section 5) |
| Panneau de lecture | Ajouté avant l'empaquetage : pause et arrêt, bas au centre puis position mémorisée, fermeture automatique, désactivable (16 décembre 2026, section 4.6 bis) |
| Interface | Bilingue français et anglais ; README en anglais (`README.md`) et en français (`README.fr.md`) |
| Windows | Windows 11 uniquement ; Intel/AMD et ARM64 (installateur ARM natif ajouté en 0.1.3 à la demande de l'utilisateur, 17 décembre 2026, section 6.2) |
| Signature, confidentialité à l'installation | Page de confidentialité et option « rechercher les mises à jour » dans l'assistant ; signature seulement sur étiquette, exe puis installateur ; demande SignPath préparée mais déposée plus tard, quand le projet aura de l'usage (décisions de l'utilisateur, 16 décembre 2026, section 6.3) |
| Mises à jour et signature | Ajoutées à la demande de l'utilisateur (16 décembre 2026) : mises à jour avant la première publication, pour que les utilisateurs de 0.1.0 les reçoivent ; installation au clic après notification, désactivable. Signature par SignPath Foundation juste après 0.1.0 (section 6.3). |
