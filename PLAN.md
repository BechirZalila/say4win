# say4win : plan de travail de la version 1

Ce plan découpe la conception ([CONCEPTION.md](CONCEPTION.md)) en étapes livrables. Il sert
aussi de mémoire entre les sessions Claude Code : toute session commence par lire la
section « État courant » et la met à jour avant de s'arrêter.

## État courant

| Champ | Valeur |
|---|---|
| Étape en cours | Aucune |
| Statut de l'étape | Étape 12 terminée, 0.1.4 publiée ; étape 10 toujours en attente du dépôt de la demande SignPath |
| Dernière étape terminée | Étape 12 : lecture en flux, mise à jour visible, sortie audio (version 0.1.4) |
| Prochaine action | Faire connaître say4win ; essai de la version ARM sur un PC ARM par l'utilisateur ou un tiers ; la demande SignPath (`installer/signpath/DEMANDE.md`) reste à déposer quand say4win aura de l'usage |
| Points bloquants | Aucun. Version ARM64 non essayée sur un PC ARM physique |
| Prochaine version | Voir « À faire pour la prochaine version » (passages délimités) |

## Règles de travail

1. **Une étape à la fois.** Une étape ne commence qu'après le feu vert explicite de
   l'utilisateur dans la conversation. Le feu vert d'une étape ne vaut pas pour la suivante.
2. **Tests obligatoires.** Chaque fonctionnalité nouvelle reçoit au moins un test. Chaque
   bogue corrigé reçoit d'abord un test qui le reproduit (rouge), puis la correction (vert).
   La suite complète passe avant tout commit.
3. **Commit et push à la fin de chaque étape**, avec la mise à jour de ce fichier dans le
   même commit : cases cochées, « État courant », entrée du journal.
4. **Commits intermédiaires** autorisés dans une étape longue, poussés eux aussi, à
   condition que la suite passe.
5. **Écart avec la conception** : le signaler à l'utilisateur, mettre à jour
   `CONCEPTION.md` après accord, et le noter dans le journal.

### Statuts des étapes

`À faire` → `En cours` → `Terminée, en attente du feu vert` → `Validée`.

Une étape est **Terminée** quand toutes ses cases sont cochées, ses critères de fin
vérifiés et le commit poussé. Elle devient **Validée** quand l'utilisateur donne le feu vert
pour la suivante.

### Reprendre le travail dans une nouvelle session

1. Lire « État courant » et l'entrée la plus récente du journal.
2. Lancer `git status` et `git log --oneline -5` : l'arbre doit être propre et à jour avec
   `origin/main`. Sinon, signaler l'écart avant toute chose.
3. Lancer la suite de tests (à partir de l'étape 0) : elle doit passer.
4. Parcourir « Trouvailles par domaine » dans `JOURNAL_DE_BORD.md` (pièges déjà connus).
5. Si l'étape en cours est « en attente du feu vert », demander le feu vert et ne rien
   commencer d'autre.

## Organisation des tests

Mise en place à l'étape 0, entretenue à chaque étape.

- `tests/` à la racine, `pytest`, un fichier de test par module (`test_langues.py`, …).
- Marqueurs :
  - `windows` : touche aux API Win32 réelles (presse-papiers, registre, raccourci).
    Lancés en local et dans la CI Windows.
  - `reseau` : appelle le service de synthèse de Microsoft. **Exclus par défaut**, lancés
    à la demande avant chaque fin d'étape qui touche à la synthèse.
- Les tests unitaires remplacent `edge-tts` et la sortie audio par des doublures : la suite
  par défaut ne dépend ni du réseau ni d'une carte son.
- La CI GitHub Actions (`windows-latest`) lance la suite par défaut à chaque push.
- Les vérifications impossibles à automatiser (écoute, applications tierces) sont des
  listes de contrôle manuelles dans l'étape concernée, cochées par l'utilisateur ou devant lui.

## Étapes

### Étape 0 : socle du projet et suite de tests

Statut : **Validée**

- [x] `pyproject.toml` (disposition `src/`, Python 3.12, dépendances et dépendances de dev).
- [x] Paquet `say4win` minimal : `__init__.py` (version), `__main__.py` (`--version`).
- [x] Configuration de pytest (marqueurs `windows` et `reseau`, `reseau` exclu par défaut).
- [x] Ruff pour le style et les imports.
- [x] Premier test : `python -m say4win --version` affiche la version.
- [x] CI GitHub Actions : installation, ruff, pytest sur `windows-latest`.
- [x] Commandes de développement ajoutées à `CLAUDE.md`.

Critères de fin : environnement créé de zéro avec les commandes documentées, suite et CI
au vert.

### Étape 1 : synthèse et lecture (prototype, partie A)

Statut : **Validée**

- [x] `synthese.py` : synthèse d'un segment avec `edge-tts`, deux nouvelles tentatives en
      cas d'échec réseau, erreur claire ensuite.
- [x] `lecture.py` : décodage MP3 en mémoire et lecture avec `miniaudio`, arrêt immédiat.
- [x] Lecture annulable de bout en bout (tâche asyncio, file vidée, son coupé).
- [x] Commande de démonstration : `python -m say4win --dire "texte"`.
- [x] Avancé depuis l'étape 3 : synthèse anticipée d'au plus deux segments (`lire`).
- Tests : nouvelles tentatives et erreur (doublure d'`edge-tts`) ; annulation pendant la
  synthèse et pendant la lecture (doublure de sortie audio) ; un test `reseau` qui
  synthétise une phrase courte et vérifie un MP3 non vide.
- [x] Contrôle manuel : écouter `--dire` en français (écoute confirmée par l'utilisateur).

### Étape 2 : raccourci et capture de la sélection (prototype, partie B)

Statut : **Validée**

- [x] `hotkey.py` : lecture d'un raccourci textuel (`alt+esc`), `RegisterHotKey`,
      boucle de messages, détection d'un raccourci déjà pris.
- [x] `selection.py` : attente du relâchement des touches, sauvegarde du presse-papiers,
      copie simulée (Ctrl+Shift+C dans les terminaux), attente du numéro de séquence,
      restauration, exclusion de l'historique du presse-papiers (contenu restauré
      seulement, limite acceptée, voir CONCEPTION.md 4.2).
- [x] Instance unique par mutex nommé.
- [x] Bascule : un appui lit, un appui pendant la lecture arrête.
- [x] `python -m say4win` fonctionne avec une seule voix (fr-FR), sans icône.
- Tests : analyse des raccourcis (valides, invalides) ; reconnaissance des fenêtres de
  terminal ; `windows` : sauvegarde et restauration du presse-papiers, absence de sélection
  détectée, deuxième instance refusée ; logique de bascule avec doublures.
- [x] Contrôle manuel : lecture depuis Edge, le Bloc-notes et Windows Terminal ;
      presse-papiers intact après lecture (confirmé par l'utilisateur).

### Étape 3 : multilingue

Statut : **Validée**

- [x] `langues.py` : normalisation, découpage en phrases (dont `؟` et `…`), détection avec
      `lingua` restreinte aux langues actives, rattachement des phrases courtes ou
      incertaines, regroupement en segments, premier segment limité à une phrase, coupe
      au-delà de 2000 caractères. Changement de langue à partir d'une confiance de 0,8
      (écart accepté, voir CONCEPTION.md 4.3).
- [x] Voix par langue (fr-FR Denise, en-US Aria, ar-TN Reem) et langue de repli.
- [x] Synthèse anticipée d'au plus deux segments (faite à l'étape 1).
- Tests : corpus de textes français, anglais, arabes et mélangés avec le découpage attendu ;
  mot étranger isolé sans changement de voix ; texte copié d'un PDF (retours à la ligne) ;
  texte vide ou sans lettres ; anticipation limitée à deux segments (doublure).
- [x] Contrôle manuel : un paragraphe français, puis anglais, puis arabe, lu avec trois voix
      (confirmé par l'utilisateur).

### Étape 4 : paramètres et traductions

Statut : **Validée**

- [x] `parametres.py` : valeurs par défaut, lecture et validation de
      `%APPDATA%\say4win\parametres.json`, champ fautif remplacé par sa valeur par défaut,
      écriture, surveillance du fichier et rechargement à chaud (raccourci compris).
- [x] Liste des voix (`edge_tts.list_voices()`) en cache, rafraîchie chaque semaine
      (`voix.py`). Elle ne sert pas à refuser une voix : Denise n'y figure plus mais
      fonctionne (CONCEPTION.md 4.6).
- [x] `i18n/fr.json`, `i18n/en.json`, fonction `t()`, choix selon la langue de Windows ou
      le champ `interface`.
- [x] Faire passer par `t()` les messages écrits en dur aux étapes 1 et 2 (`__main__.py`,
      `ErreurSynthese`).
- [x] Contrôle manuel : débit, raccourci, interface et champ invalide modifiés à chaud
      dans le fichier (confirmé par l'utilisateur).
- Tests : fichier absent, corrompu, champ invalide, version inconnue ; aller-retour
  écriture puis lecture ; rechargement après modification ; mêmes clés dans `fr.json` et
  `en.json` ; toute clé utilisée dans le code existe ; cache de voix périmé ou absent.

### Étape 5 : icône, démarrage, notifications, journaux

Statut : **Validée**

- [x] `tray.py` : icône et menu de la section 4.6 de la conception, construit à partir d'un
      modèle de menu indépendant de `pystray`. Le menu ajoute la voix par défaut et la voix
      choisie de chaque langue même si elles manquent à la liste publiée (cas de Denise),
      ainsi que les voix alternatives (Henri, Guy, Hedi). « Lire le presse-papiers » à la
      place de « Lire la sélection » (écart accepté).
- [x] `demarrage.py` : clé Run, case du menu fidèle à l'état réel du registre.
- [x] Notifications des échecs (réseau, sélection vide, raccourci pris, voix inconnue) par
      `Icon.notify` de pystray, dans `application.py` plutôt qu'un module à part.
- [x] Journaux avec rotation dans `%LOCALAPPDATA%\say4win\logs\` (`journaux.py`).
- [x] Correction d'un défaut de l'étape 3 : phrase arabe courte lue avec la voix voisine
      (règle de l'alphabet, écart accepté).
- Tests : modèle de menu (voix par langue, coches, libellés dans les deux langues) ;
  `windows` : clé Run écrite, lue et supprimée sur une clé de test ; **aucun texte lu
  n'apparaît dans les journaux** (test de non-fuite) ; rotation.
- [x] Contrôle manuel : menu complet, changement de voix appliqué à la lecture suivante,
      inscription au démarrage visible dans le Gestionnaire des tâches (sous le nom
      « Python » en développement). Redémarrage de session non fait.

### Étape 5 bis : panneau de lecture

Statut : **Validée** (ajoutée à la demande de l'utilisateur avant l'étape 6)

- [x] `lecture.py` : pause et reprise (silence joué, sortie audio gardée ouverte), signal
      du premier son.
- [x] Paramètres `panneau` et `panneau_position`.
- [x] `panneau.py` : fenêtre `tkinter` sans bordure, au-dessus des autres, sans prendre le
      focus, déplaçable ; animation d'attente puis de lecture ; Pause/Reprendre, Arrêter ;
      fermeture automatique.
- [x] Branchement : affiché dès l'appui sur le raccourci, caché si rien n'est sélectionné,
      case du menu, position mémorisée.
- Tests : pause et reprise avec le pilote NULL ; validation des nouveaux champs ; logique
  d'état et de position du panneau ; enchaînement attente, lecture, pause, fin.
- Contrôle manuel : texte long (animation d'attente puis lecture), pause et reprise,
  arrêt depuis le panneau et par le raccourci, déplacement puis position retrouvée,
  focus conservé par la fenêtre de travail, désactivation par le menu.
- [x] Correction : long silence après la première phrase d'un texte long (segments
      progressifs).
- [x] Correction : « Aucun texte sélectionné » par intermittence (touche masque).

### Étape 6 : empaquetage

Statut : **Validée**

- [x] Spécification PyInstaller en mode dossier, icône de l'application.
- [x] Dossier `licenses/` avec les licences des dépendances (LGPL de `edge-tts` et `pystray`).
- [x] Construction dans la CI, exécutable en artefact.
- [x] Taille réduite : lingua recompilé avec les 12 langues du menu, extensions inutiles de
      Pillow et fuseaux de Tcl exclus (339 Mo → 91 Mo).
- [x] Constructions seulement dans la CI ; `installer/recuperer.py` télécharge celle d'un
      commit pour les contrôles manuels.
- [x] Journal de bord `JOURNAL_DE_BORD.md` (demande de l'utilisateur).
- [x] Le lancement au démarrage apparaît sous le nom « say4win » (et non « Python ») dans
      les applications de démarrage du Gestionnaire des tâches.
- Tests : l'exécutable construit répond à `--version` ; les données (`i18n`, icônes) sont
  bien embarquées ; les licences attendues sont présentes.

### Étape 7 : installateur

Statut : **Validée**

- [x] Script Inno Setup, compilé seulement dans la CI (rien à installer sur le poste) :
      installation par utilisateur dans `%LOCALAPPDATA%\Programs\say4win`,
      assistant en français et en anglais, options « lancer au démarrage » et « menu
      Démarrer », désinstallation propre (clé Run, paramètres en option).
- [x] Construction de l'installateur dans la CI, publication dans les *Releases* sur
      étiquette `vX.Y.Z` (étape de publication écrite, pas encore exécutée : aucune
      étiquette avant l'étape 9).
- Tests (CI) : installation silencieuse, présence des fichiers et de la clé Run,
  désinstallation silencieuse, absence de résidus.
- Contrôle manuel : installation par l'assistant sur un compte sans droits administrateur.

### Étape 8 : mises à jour

Statut : **Validée**

- [x] Module `mises_a_jour` : version publiée (API GitHub), comparaison avec
      `__version__`, téléchargement, contrôle SHA-256, lancement de l'installateur
      (CONCEPTION.md, 6.4).
- [x] Menu : case « Rechercher les mises à jour », « Rechercher maintenant », « Installer
      la version X » ; paramètre `mises_a_jour` ; notifications ; recherche au démarrage
      puis toutes les 24 heures.
- [x] Installateur : option de relance et attente de la fin de say4win ; mise à jour sans
      toucher à « Lancer au démarrage ».
- [x] CI : fichier `.sha256` publié avec l'installateur dans la *Release*.
- Tests : comparaison de versions, réponse de l'API simulée, empreinte fausse refusée,
  menu, aucune lecture interrompue sans clic ; dans la CI, mise à jour silencieuse réelle
  avec relance.
- Contrôle manuel : *Release* simulée par un petit serveur local.

### Étape 9 : recette et première publication

Statut : **Validée**

- [x] Critères d'acceptation de la section 8 de la conception, un par un, devant
      l'utilisateur (les 7 validés le 2026-12-16 sur l'installateur 0.1.0 de 2b3dcee).
- [x] README complétés (installation, usage, limites, confidentialité).
- [x] Étiquette `v0.1.0` et *Release* publique, **après accord explicite de l'utilisateur**
      (accord donné le 2026-12-16).

### Étape 10 : signature

Statut : **Préparée, en attente du dépôt de la demande**

- [x] `PRIVACY.md` et section « Code signing policy » des README (exigences de SignPath
      Foundation).
- [x] Installateur : page de confidentialité (FR/EN) et option « rechercher les mises à
      jour automatiquement » ; version du produit identique sur l'exe et l'installateur.
- [x] CI : signature de `say4win.exe` puis de l'installateur sur étiquette, inactive tant
      que les réglages SignPath ne sont pas définis ; empreinte calculée après signature.
- [x] Dossier de demande (`installer/signpath/`) : réponses du formulaire, configurations
      d'artefacts, réglages à faire après acceptation.
- [ ] **Demande déposée par l'utilisateur**, plus tard, quand say4win aura de l'usage ;
      puis réglages SignPath et première publication signée (hors de cette étape).
- Tests : option des mises à jour (installation neuve, fichier existant, mise à jour
  silencieuse), page de confidentialité présente, étapes de signature conditionnées.

### Étape 11 : installateurs Intel et ARM64 (version 0.1.3)

Statut : **Terminée, étiquette `v0.1.3` posée avec l'accord de l'utilisateur** (demandée
le 17 décembre 2026 : un exécutable Intel et un exécutable ARM par la CI).

- [x] CI : job `construction` en matrice, `windows-latest` (x64) et `windows-11-arm`
      (arm64), Python natif de chaque architecture ; artefacts `say4win-<sha>` (Intel,
      nom inchangé) et `say4win-<sha>-arm64` ; job `publication` qui crée une seule
      *Release* avec les deux installateurs, une fois les deux constructions réussies.
- [x] Noms : `say4win-X.Y.Z-setup.exe` (Intel, inchangé) et
      `say4win-X.Y.Z-setup-arm64.exe` ; les versions 0.1.0 à 0.1.2 prennent le fichier qui
      finit par `-setup.exe` et ne voient donc jamais l'installateur ARM.
- [x] `say4win.iss` : `Architectures` et `NomSortie` passés par `installateur.py`
      (`x64compatible` ou `arm64`).
- [x] `mises_a_jour.py` : installateur choisi selon l'architecture du Python en cours ;
      une copie ARM prend l'installateur Intel si la *Release* n'en a pas d'ARM.
- [x] `recuperer.py --arm64` ; configuration SignPath de l'installateur étendue aux deux
      noms.
- [x] README et CONCEPTION.md (cible, 6.2, 6.4, décisions) ; version 0.1.3.
- Tests : noms et choix des installateurs, commande Inno Setup par architecture, flux de
  la CI (matrice, artefacts, publication unique), `recuperer`, en-tête PE de l'exe
  construit (`empaquetage`) ; dans la CI ARM, installation et désinstallation réelles.
- Limite : aucun PC ARM physique ; le raccourci, l'icône et le son de la version ARM ne
  sont pas vérifiés (signalé dans les README).

### Étape 12 : version 0.1.4

Statut : **Terminée, étiquette `v0.1.4` posée avec l'accord de l'utilisateur** (ouverte
le 29 décembre 2026 avec son feu vert, en commençant par la latence).

- [x] Délai décomposé : sur 94 lectures du journal, 2,9 s en médiane, dont 0,3 s de capture
      et de détection et 2,5 s de synthèse ; ouverture du son 0,04 s. Le service envoie ses
      premiers octets après 0,8 à 1,7 s, puis le MP3 complet 0,2 à 1,2 s plus tard.
- [x] Lecture en flux (`FluxMp3`, `decoder_flux`), écart à CONCEPTION.md accepté par
      l'utilisateur. Mesure sur 24 synthèses, hors capture : premier son 1,0 à 1,2 s en
      médiane selon la longueur, au lieu de 1,3 à 2,2 s ; gain médian 0,63 s.
- [x] Délais de chaque synthèse journalisés (premiers octets, complète), sans le texte.
- [x] Écoute dans l'application réelle par l'utilisateur : « plus fluide ».
- Limite, critère 1 (1,5 s) pas toujours atteint : 2,5 et 3,1 s sur les deux lectures du
      premier essai, 2,0 et 1,2 s sur celles du suivant. Au premier, le service avait mis
      1,6 à 2,1 s à envoyer ses premiers octets ; sans le flux, il aurait fallu attendre 0,8 et
      1,6 s de plus. Piste restante : ouvrir la connexion dès l'appui (0,3 s au plus), non
      retenue pour l'instant.
- [x] Fenêtre de progression de la mise à jour (`progression.py`), sur le modèle de
      bt_speaker : pourcentage, annulation, passage à l'installateur, échec affiché. Corrigé au
      passage : un second clic lançait un second téléchargement, et un installateur impossible
      à lancer ne donnait aucun message.
- [x] Essai réel de la mise à jour par l'utilisateur, d'une copie installée vers une version
      0.1.99 simulée : progression, installation et redémarrage. L'annulation n'apparaît pas
      dans cet essai (vérifiée par les tests seulement). La fenêtre appartenant à la version de
      départ, elle ne se verra pas de 0.1.3 à 0.1.4.
- [x] Notification de nouvelle version cliquable, à la demande de l'utilisateur : le clic
      lance la mise à jour comme l'entrée du menu.
- [x] Clic sur la vraie notification : confirmé par l'utilisateur (pas de trace de cet essai
      dans le journal de l'application au moment de le noter).
- [x] Changement de sortie audio pendant une lecture : la source du son est conservée quand
      miniaudio change de périphérique, et une sortie muette depuis 1 s est rouverte
      (abandon avec notification après 10 s sans aucune sortie). Vérifié sur le pilote simulé
      et sur WASAPI en provoquant l'arrêt et le redémarrage.
- [x] Essai réel par l'utilisateur : la lecture continue au changement de sortie, sans
      réouverture forcée dans le journal.
- [x] Version 0.1.4 et README. Les courts passages entre délimiteurs sont laissés à une version
      suivante.

## À faire pour la prochaine version

Problèmes relevés par l'utilisateur après la publication de 0.1.2 (17 décembre 2026), à
traiter dans une étape à ouvrir avec son feu vert. Chaque correction commence par un test
qui reproduit le problème.

- [x] **Latence du premier son** : traitée à l'étape 12 (lecture en flux).
- [x] **Mise à jour silencieuse** : traitée à l'étape 12 (fenêtre de progression).
- [x] **Coupure lors du changement de la source audio** : traitée à l'étape 12.
- [ ] **Courts passages entre délimiteurs dans une autre langue** : pour une phrase de la
      forme `(court texte en langue 1) « long texte en langue 2 »`, ou un court passage
      entouré de guillemets, parenthèses, crochets, etc. suivi d'un long texte dans une autre
      langue, le tout dans la même phrase, la détection (`langues.py`, une langue par phrase)
      retient la langue 2 pour toute la phrase et lit donc le court passage en langue 1 avec
      la voix de la langue 2. Reconnaître séparément les passages délimités, quel que soit le
      délimiteur (guillemets droits, anglais, français `« »`, allemands, `‹ ›`, japonais
      `「 」`, parenthèses, crochets, accolades, tirets cadratins, etc.) : détecter la langue
      de chaque passage et du reste de la phrase, puis les lire chacun avec la voix qui
      convient. Points à trancher à l'ouverture de l'étape : passages très courts (un ou
      deux mots, où la détection est peu fiable, avec repli sur la langue du contexte),
      délimiteurs imbriqués ou non fermés, apostrophes confondues avec des guillemets
      simples, et écart éventuel avec CONCEPTION.md (à y consigner d'abord avec l'accord de
      l'utilisateur).

## Journal

Entrées les plus récentes en haut : date, étape, ce qui a été fait, commit.

- **2026-12-29** : publication de 0.1.4, avec l'accord explicite de l'utilisateur (étiquette
  sur aa07878). Notes en français et en anglais, avec un lien vers la politique de signature.
  Empreintes des fichiers publiés vérifiées ; une 0.1.3 voit la mise à jour.

- **2026-12-29** : étape 12 terminée, version 0.1.4 préparée à la demande de l'utilisateur
  (lecture en flux, fenêtre et notification de mise à jour, changement de sortie audio).
  Étiquette en attente de son accord. Commits 6e2bfdf, 860009f, ada0458, 70a3e3e et celui de
  clôture.

- **2026-12-29** : étape 12, mise à jour réelle vers une version simulée confirmée par
  l'utilisateur ; à sa demande, un clic sur la notification lance la mise à jour (pystray
  ignorait ce message de Windows). Non publié.

- **2026-12-29** : étape 12, changement de sortie audio confirmé par l'utilisateur. Essai
  réel de la mise à jour préparé : installateur de la CI (commit ada0458) et *Release* 0.1.99
  simulée par un serveur local, dans `dist/essai-maj` (non versionné).

- **2026-12-29** : étape 12, coupure au changement de sortie audio corrigée (journal de
  bord #35). Tests d'abord ; reste l'essai avec de vrais appareils. Non publié.

- **2026-12-29** : étape 12, fenêtre de progression de la mise à jour demandée par
  l'utilisateur sur le modèle de bt_speaker. Tests d'abord ; affichage réel vérifié par
  captures avec un téléchargement simulé ; le passage à l'installateur reste à essayer sur
  une copie installée. Lecture en flux écoutée par l'utilisateur. Non publié.

- **2026-12-29** : étape 12 ouverte, latence du premier son. Mesures d'abord, puis lecture en
  flux : le son commence dès l'arrivée du début du MP3, décodé dans un fil à part. Une coupure
  en cours de segment ne répète pas le son. Difficulté : le décodeur de miniaudio garde les
  octets en réserve, il faut les lui donner trame par trame (journal de bord #33). Tests
  d'abord ; reste l'écoute dans l'application réelle. Non publié.

- **2026-12-17** : étape 11 terminée (demandée par l'utilisateur). Une construction par
  architecture dans la CI : `windows-latest` (Intel) et `windows-11-arm` (ARM64, Python
  3.12 natif, lingua recompilé avec Rust sur place, Inno Setup 6.6 préinstallé), les deux
  réussies du premier coup, tests d'installation réelle compris. Noms des
  installateurs choisis pour que 0.1.0 à 0.1.2 ne voient jamais celui d'ARM ; la CI
  publie une seule *Release* (job `publication`). `mises_a_jour.py`, `installateur.py`,
  `recuperer.py --arm64` et `say4win.iss` adaptés, tests d'abord ; 374 tests par défaut
  (hors `test_selection.py`, voir journal de bord #32). Version 0.1.3 ; étiquette `v0.1.3`
  posée avec l'accord explicite de l'utilisateur. Commits 971a5a6, 1d949c6 et celui de
  clôture.

- **2026-12-17** : publication de 0.1.2 (correction Acrobat Reader), avec l'accord
  explicite de l'utilisateur ; les copies 0.1.0 et 0.1.1 la reçoivent par la mise à jour.

- **2026-12-17** : correction après 0.1.1, « Aucun texte sélectionné » dans Acrobat Reader
  (journal de bord #30). Mesure dans la vraie application : le texte arrive jusqu'à 1,3 s
  après le début de la copie. La capture attend le texte (2 s au plus) puis le calme du
  presse-papiers, début de copie attendu 0,8 s, classe de la fenêtre journalisée
  (PRIVACY.md et README mis à jour). Tests d'abord ; 373 tests par défaut. Contrôle dans
  Acrobat confirmé par l'utilisateur (version lancée depuis les sources). Non publié.

- **2026-12-16** : publication de 0.1.1, avec l'accord explicite de l'utilisateur.
  L'étiquette `v0.1.0` précédait l'étape 10 : son installateur n'avait ni la page de
  confidentialité ni l'option des mises à jour, exigées par SignPath Foundation pour la
  forme publiée. 0.1.1 les contient ; les copies 0.1.0 la reçoivent par la mise à jour.

- **2026-12-16** : étape 10 préparée. Conditions de SignPath Foundation relues (pages du
  site et de la documentation, formulaire lu en captures). `PRIVACY.md` ; section « Code
  signing policy » des README (mention exigée, rôles, 0.1.0 non signée). Installateur :
  page de confidentialité FR/EN, option « Rechercher les mises à jour automatiquement »
  (décochée : `"mises_a_jour": false` écrit sans toucher aux autres champs ; gardée
  cochée par les mises à jour silencieuses), nom et version de produit identiques à
  l'exe. CI : sur étiquette et seulement si les réglages SignPath existent, signature de
  l'exe, installateur construit avec l'exe signé, signature de l'installateur, empreinte
  recalculée (`installateur.py --empreinte`) ; action `signpath/...@v3`, attente
  d'approbation jusqu'à une heure. `installer/signpath/` : configurations d'artefacts et
  `DEMANDE.md`. Tests : 371 par défaut, 10 d'installation réelle dans la CI. Contrôle de
  l'assistant confirmé par l'utilisateur. Journal de bord : entrée #29. Reste : dépôt de
  la demande par l'utilisateur, puis réglages et première publication signée. Commits
  db83f8c et celui de clôture.

- **2026-12-16** : étape 9 terminée. README anglais et français complétés (installation et
  SmartScreen, utilisation, tableau des paramètres, mises à jour, désinstallation,
  confidentialité, limites, développement) ; `mises_a_jour` ajouté à l'exemple de
  CONCEPTION.md 4.7. Délai entre l'appui et le premier son journalisé (critère 1).
  Version 0.1.0. Recette : les 7 critères de CONCEPTION.md section 8 validés par
  l'utilisateur sur l'installateur 0.1.0 de la CI (2b3dcee). Étiquette `v0.1.0` posée sur
  ce commit de clôture avec l'accord explicite de l'utilisateur ; la CI publie la
  *Release*. Suite : 362 tests par défaut. Aucun nouvel incident au journal de bord.

- **2026-12-16** : étape 8 terminée (ajoutée à la demande de l'utilisateur ; l'ancienne
  étape 8 devient 9, la signature SignPath devient 10, CONCEPTION.md 6.3 et 6.4).
  `mises_a_jour.py` : dernière *Release* par l'API GitHub (404 compris comme « aucune »,
  brouillons et préversions ignorés), comparaison de versions (`.dev0` avant la finale),
  téléchargement avec contrôle SHA-256 (fichier supprimé si l'empreinte diffère),
  installateur lancé détaché avec `/SILENT /MERGETASKS=!demarrage /RELANCER /ATTENDRE=pid`,
  recherche 30 s après le démarrage puis toutes les 24 h ; variable
  `SAY4WIN_URL_MISES_A_JOUR` pour une *Release* simulée. Menu : sous-menu « Mises à
  jour » (case et « Rechercher maintenant »), entrée « Installer la version X » ; champ
  `mises_a_jour` ; six notifications FR/EN ; copie non installée : ouverture de la page.
  `say4win.iss` : attente du processus (OpenProcess, WaitForSingleObject) et relance.
  `installateur.py` écrit le `.sha256`, publié avec l'installateur. Tests : 361 par défaut,
  6 d'installation réelle dans la CI dont une mise à jour silencieuse avec relance, 1 réseau
  (GitHub). Contrôle manuel confirmé par l'utilisateur avec une *Release* simulée par un
  serveur local. Aucun nouvel incident au journal de bord. Commits cf96de8 et celui de
  clôture.

- **2026-12-16** : étape 7 terminée. `installer/say4win.iss` (UTF-8 avec BOM, fins de ligne
  CRLF) : installation par utilisateur dans `{userpf}\say4win` sans droits administrateur,
  Windows 11 seulement, assistant français et anglais, tâches « démarrage » et « menu
  Démarrer », détection de l'application lancée par son mutex, nettoyage de `_internal`
  lors d'une mise à jour, désinstallation : programme, raccourci, journaux, valeur Run si
  elle lance cette copie (même créée par le menu), paramètres sur question ou avec
  `/SUPPRIMERPARAMETRES`. `installateur.py` le compile avec Inno Setup 6, préinstallé sur
  la CI. Tests : 7 de cohérence entre le script et l'application (suite par défaut), 5
  d'installation et désinstallation réelles (`installateur`, CI seulement). CI : installateur
  de 38 Mo en artefact, *Release* créée sur étiquette `vX.Y.Z` si elle correspond à
  `__version__`. `recuperer.py --installateur` le télécharge. Suite : 312 tests par défaut.
  Aucun nouvel incident au journal de bord. Contrôle manuel confirmé par l'utilisateur
  (assistant, options, démarrage, désinstallation). Commits bc06b63 et celui de clôture.

- **2026-12-16** : étape 6 terminée. `installer/` : spécification PyInstaller en mode
  dossier (fenêtré, icône 16 à 256 px dessinée comme celle de la zone de notification,
  ressource de version `FileDescription` « say4win », qui corrige le nom « Python » au
  démarrage), `construire.py` (roue de lingua, environnement `build/env`, PyInstaller,
  licences de 22 bibliothèques plus Python, Tcl/Tk et PyInstaller), `recuperer.py`
  (télécharge la construction de la CI d'un commit). `edge_tts` et `pystray` livrés en
  sources remplaçables. Option `--diagnostic` (chaque composant chargé sans réseau ni son)
  et sorties rétablies pour la ligne de commande de l'exécutable fenêtré. Taille : 339 Mo
  à l'origine, dont 291 Mo pour lingua ; lingua recompilé depuis lingua-rs v1.8.0 avec
  les 12 langues du menu, Pillow et Tcl allégés : 91 Mo. Kaspersky bloquant la compilation
  Rust sur le poste, les constructions se font seulement dans la CI (job `construction` :
  roue lingua en cache, tests `empaquetage`, artefacts) ; outils de construction retirés
  du poste. Journal de bord créé à la demande de l'utilisateur, avec 28 incidents, et
  règle d'entretien dans CLAUDE.md. Suite : 304 tests par défaut, 8 tests `empaquetage`
  verts sur la construction de la CI. Contrôle manuel confirmé par l'utilisateur (version
  de 339 Mo puis version réduite, démarrage affiché « say4win »). Commits 79091a6,
  13993c2, 5ec0661 et celui de clôture.

- **2026-12-16** : étape 5 bis terminée (panneau de lecture, demandé par l'utilisateur
  avant l'empaquetage). `panneau.py` : fenêtre `tkinter` dans son propre fil, montrée et
  cachée par `SetWindowPos` avec `SWP_NOACTIVATE` et le style `WS_EX_NOACTIVATE` (un
  simple `deiconify` prenait le focus à la fenêtre de travail, vérifié), animation
  d'attente puis de lecture, Pause/Reprendre et Arrêter, déplacement mémorisé
  (`panneau_position`), fermeture une seconde après la fin. Tk est libéré dans son fil
  (sinon « Tcl_AsyncDelete » arrêtait le processus). `lecture.py` : la pause joue du
  silence sans fermer la sortie ; l'arrêt rend la main aussitôt (fermeture du périphérique
  dans un fil à part, l'ancien arrêt prenait parfois un peu plus de 200 ms). La bascule
  émet `attente`, `lecture`, `fin`, `arret`, `erreur`. Case « Afficher le panneau de
  lecture » dans le menu. Deux bogues trouvés au contrôle manuel, chacun reproduit
  d'abord par un test : (1) silence d'une vingtaine de secondes après la première phrase
  d'un texte de 1117 caractères, le reste formant un seul segment (synthèse mesurée :
  21 s pour 1100 caractères) ; segments désormais progressifs (×2, minimum 150) ;
  (2) « Aucun texte sélectionné » par intermittence : Échap avalé par le raccourci, Alt
  relâché seul activait la barre de menu de la fenêtre et le Ctrl+C simulé s'y perdait
  (reproduit dans le Bloc-notes) ; touche neutre `vkE8` envoyée dès la réception du
  raccourci. Suite : 288 tests par défaut verts. Contrôle manuel confirmé par
  l'utilisateur (six contrôles du panneau et les deux corrections).

- **2026-12-16** : étape 5 terminée. `menu.py` (modèle de menu indépendant de pystray :
  statut, lecture du presse-papiers, arrêt, voix par langue, langues actives, débit,
  démarrage, paramètres, journaux, à propos, quitter), `tray.py` (icône dessinée avec
  Pillow, couleur selon l'état, notifications `Icon.notify`), `demarrage.py` (clé Run,
  `pythonw -m say4win` en développement), `journaux.py` (rotation 1 Mo, trois fichiers ;
  test de non-fuite du texte lu). `application.py` : `Controleur` des actions du menu,
  `Rechargeur.modifier` (écriture du fichier sans double rechargement), `Bascule.lancer`
  et états affichés ; un raccourci pris au démarrage laisse l'application active
  (`tolerer_echec`). Écarts acceptés : « Lire le presse-papiers » ; phrases courtes dans un
  alphabet propre à une langue active (arabe, cyrillique, kana) gardées dans leur langue,
  défaut de l'étape 3 trouvé en écrivant le test de non-fuite. Bogues corrigés avec un
  test d'abord : clignotement de l'état quand une lecture en remplace une autre, état
  bloqué sur « lecture » après une lecture vide, Henri absent du menu (voix alternatives
  de la conception ajoutées). Démarrage affiché « Python » en développement, à vérifier à
  l'étape 6. Après le commit d'étape, correction (test d'abord) des journaux affichés en
  double dans la console (`basicConfig` réservé à `--dire`). Suite : 243 tests par défaut
  et 8 tests `reseau` verts.

- **2026-12-16** : étape 4 terminée. `parametres.py` (valeurs par défaut, validation champ
  par champ, champ fautif remplacé et signalé, fichier corrompu jamais écrasé, écriture
  atomique, `Surveillant` par scrutation avec attente d'un fichier stable), `i18n/` (`t()`,
  langue de Windows ou champ `interface`, tous les messages et l'aide de la ligne de
  commande traduits), `voix.py` (cache hebdomadaire de la liste des voix, ancien cache
  gardé hors ligne). `Rechargeur` dans `application.py` : langues, voix, débit, interface
  et raccourci appliqués à chaud ; `Raccourci.changer` enregistre le nouveau raccourci
  avant de libérer l'ancien, qui reste actif si le nouveau est pris. Nouvelle option
  `--parametres`. Découverte : Microsoft ne publie plus `fr-FR-DeniseNeural` ni Henri dans
  `list_voices()` (fr-FR : Yvette et Yves seulement), mais elles fonctionnent ; la
  validation par la liste, d'abord écrite, a été retirée et l'utilisateur garde Denise
  par défaut après écoute comparée avec Yvette. Suite : 184 tests par défaut et 5 tests
  `reseau` verts. Contrôle manuel des paramètres confirmé.

- **2026-12-16** : étape 3 terminée. `langues.py` : paragraphes normalisés (retours à la
  ligne des PDF), découpage en phrases (`.`, `!`, `?`, `…`, `؟`, `。`, guillemets fermants,
  « 3.14 » et les URL non coupés), détection `lingua` restreinte aux langues actives,
  rattachement des phrases courtes, segments de même langue, premier segment d'une phrase,
  coupe à 2000 caractères. L'application et `--dire` lisent avec Denise, Aria ou Reem selon
  la langue ; `--voix` impose une voix unique. Détection lancée hors de la boucle asyncio
  (`asyncio.to_thread`). Écart accepté par l'utilisateur : seuil de **0,8** pour changer de
  langue, car avec 0,5 « Le meeting est à 10h. » (0,71) et « J'ai lu ton email ce matin. »
  (0,51) passaient en anglais ; contrepartie mesurée : « To be or not to be, that is the
  question. » (0,78) reste en français dans un texte français. Texte fait seulement de
  phrases courtes : détection sur le texte entier. Suite : 110 tests par défaut et 4 tests
  `reseau` verts. Contrôle manuel trilingue confirmé.

- **2026-12-16** : étape 2 terminée. `hotkey.py` (analyse des raccourcis textuels,
  `RegisterHotKey` avec `MOD_NOREPEAT`, erreur 1409 traduite en `RaccourciPris`),
  `selection.py` (capture par le presse-papiers avec sauvegarde et restauration),
  `application.py` (instance unique par mutex, boucle asyncio de fond, bascule
  lecture/arrêt), `python -m say4win` lit la sélection avec Denise. Écarts acceptés par
  l'utilisateur : raccourci par défaut **Alt+Échap** (Ctrl+Alt+Espace déjà pris sur le
  poste, propriétaire inconnu) ; seul le contenu restauré est exclu de l'historique Win+V,
  le texte lu peut y apparaître (CONCEPTION.md 4.2 et 10). Deux bogues corrigés, chacun
  avec un test écrit d'abord : « prêt » affiché avant l'échec d'enregistrement du
  raccourci (rappel `sur_pret`) ; une erreur du presse-papiers faisait tomber la boucle du
  raccourci (`Bascule.appui` la capture et la signale). Incident : une application
  inconnue a tenu le presse-papiers ouvert un moment (OpenClipboard, erreur 5), tests
  `windows` de capture en échec jusqu'à sa libération. Suite : 66 tests par défaut verts.
  Contrôle manuel confirmé (Edge, Bloc-notes, Windows Terminal, presse-papiers intact).

- **2026-12-16** : étape 1 terminée. `synthese.py` (`synthetiser` avec deux nouvelles
  tentatives à 0,5 s et 1 s, `max_retries=0` côté edge-tts ; `lire` annulable avec au plus
  deux segments d'avance), `lecture.py` (décodage 24 kHz mono, `SortieMiniaudio`, un
  périphérique par segment fermé à l'annulation). Les tests de lecture utilisent le pilote
  NULL de miniaudio, qui simule un périphérique sans carte son. Arrêt mesuré sous 200 ms.
  Échantillon `tests/donnees/bonjour.mp3` produit par edge-tts. Suite : 23 tests par
  défaut et 4 tests `reseau` verts (fr-FR, en-US, ar-TN, voix inconnue). Mesure : 1,5 s de
  synthèse pour une phrase de 5,4 s, à surveiller pour le critère d'acceptation 1
  (premier segment limité à une phrase à l'étape 3).

- **2026-12-16** : étape 0 terminée. Python 3.12.10 installé pour tout le système par
  l'utilisateur (`C:\Program Files\Python312`, pas encore dans le PATH de la session
  Claude Code au moment de l'étape). `pyproject.toml` avec toutes les dépendances de la
  conception (installées sans erreur : edge-tts 7.4.2, lingua 2.2.0, miniaudio 1.73,
  pystray 0.19.5, Pillow 13.0.0, pywin32 312), paquet minimal, marqueurs pytest, ruff,
  `.gitattributes` (fins de ligne LF), CI `tests.yml`. Suite : 3 tests verts.

- **2026-12-16** : planification. Création de PLAN.md (étapes, règles, protocole de
  reprise, organisation des tests) et des règles de travail dans CLAUDE.md. En attente du
  feu vert pour l'étape 0.
