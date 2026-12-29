# Journal de bord : say4win

Journal des problèmes non évidents rencontrés pendant le développement de say4win :
symptôme, diagnostic, cause, résolution, et ce qu'il faut en retenir. Inspiré de la skill
`journal-embarque`, adapté à un projet logiciel : les trouvailles sont regroupées par
domaine technique au lieu de l'être par carte.

Règles de tenue (voir aussi CLAUDE.md) :
- une entrée dès qu'un problème non évident est résolu, pas en fin de session ;
- numéros `#N` continus sur tout le journal ; on ajoute, on ne réécrit pas le passé ;
- message d'erreur exact, cause *certaine* ou *probable*, pistes écartées ;
- heure réelle (`Get-Date -Format "yyyy-MM-dd HH:mm"`) ; si elle n'est pas connue, l'écrire ;
- pas de secret, pas de texte lu par l'application (seulement sa longueur) ;
- pas de tiret cadratin ni demi-cadratin.

## Synthèse

| # | Date | Domaine | Problème | Statut |
|---|------|---------|----------|--------|
| 1 | 2026-12-16 | Win32 | `OpenClipboard` refusé pendant les tests | contourné |
| 2 | 2026-12-16 | Détection | Découpage en phrases cassé par « … » précédé d'une espace | résolu |
| 3 | 2026-12-16 | Détection | Phrases françaises avec anglicismes lues en anglais | résolu |
| 4 | 2026-12-16 | Interface | Test i18n trompé par une docstring | résolu |
| 5 | 2026-12-16 | Synthèse | Voix par défaut absente de la liste publiée par Microsoft | résolu |
| 6 | 2026-12-16 | Journalisation | Test de rotation sur le mauvais gestionnaire | résolu |
| 7 | 2026-12-16 | Interface | pystray et le nombre d'arguments des actions | résolu |
| 8 | 2026-12-16 | Application | État « prêt » affiché entre deux lectures | résolu |
| 9 | 2026-12-16 | Application | État bloqué sur « lecture » après un texte vide | résolu |
| 10 | 2026-12-16 | Interface | Voix Henri absente du menu | résolu |
| 11 | 2026-12-16 | Empaquetage | Démarrage automatique affiché sous le nom « Python » | résolu (#21) |
| 12 | 2026-12-16 | Détection | Phrase arabe courte lue avec la mauvaise voix | résolu |
| 13 | 2026-12-16 | Journalisation | Journaux affichés en double dans la console | résolu |
| 14 | 2026-12-16 | Poste | %APPDATA% et HKCU virtualisés dans les outils de Claude Code | contourné |
| 15 | 2026-12-16 | Poste | `run_in_terminal` refuse le non-ASCII | contourné |
| 16 | 2026-12-16 | Audio | Arrêt parfois au-delà de 200 ms | résolu |
| 17 | 2026-12-16 | Interface | Le panneau Tk volait le focus | résolu |
| 18 | 2026-12-16 | Interface | Arrêt brutal `Tcl_AsyncDelete` | résolu |
| 19 | 2026-12-16 | Synthèse | Long silence après la première phrase | résolu |
| 20 | 2026-12-16 | Win32 | « Aucun texte sélectionné » par intermittence | résolu |
| 21 | 2026-12-16 | Empaquetage | Exécutable fenêtré bloqué sur `--version` | résolu |
| 22 | 2026-12-16 | Empaquetage | `_cffi_backend` absent de l'exécutable | résolu |
| 23 | 2026-12-16 | Empaquetage | 339 Mo dont 291 Mo pour lingua | résolu |
| 24 | 2026-12-16 | Poste | Kaspersky bloque la compilation Rust de lingua | contourné (CI) |
| 25 | 2026-12-16 | Poste | Dossier impossible à renommer pendant la compilation | contourné |
| 26 | 2026-12-16 | Poste | Clonage de lingua-rs très lent | contourné |
| 27 | 2026-12-16 | CI | Test des licences en échec sur la CI seulement | résolu |
| 28 | 2026-12-16 | Poste | Dossier de l'application à moitié supprimé par le script de récupération | résolu |
| 29 | 2026-12-16 | Poste | Formulaire de SignPath illisible hors navigateur | contourné |
| 30 | 2026-12-17 | Win32 | « Aucun texte sélectionné » dans Acrobat Reader | résolu en partie |
| 31 | 2026-12-17 | Poste | Vérification de mise à jour muette puis coupée | contourné |
| 32 | 2026-12-17 | Poste | `OpenClipboard` refusé dans tous les tests de `test_selection.py` | contourné (CI) |
| 33 | 2026-12-29 | Audio | Le décodage en flux attend la suite au lieu de rendre le son déjà reçu | résolu |
| 34 | 2026-12-29 | Poste | Commande bloquée prise pour un test bloqué | résolu |
| 35 | 2026-12-29 | Audio | Son coupé au changement de sortie, panneau toujours en lecture | résolu |

## Trouvailles par domaine

<!-- Une ligne par piège : piège, solution ou vérification, (#entrées). -->

### Win32 : raccourci, presse-papiers, fenêtres
- Le presse-papiers peut être tenu ouvert par une autre application : réessayer `OpenClipboard` quelques fois au lieu d'échouer. (#1)
- Un raccourci Alt+touche avale la touche : l'application au premier plan ne voit qu'Alt seul et active sa barre de menu au relâchement, ce qui mange le Ctrl+C simulé. Envoyer une touche neutre (`vkE8`, comme AutoHotkey) tant qu'Alt est tenu. (#20)
- Montrer une fenêtre sans voler le focus : `WS_EX_NOACTIVATE` et `SetWindowPos(..., SWP_NOACTIVATE)` ; un `deiconify` Tk active la fenêtre. (#17)

- Une application peut signaler la copie (numéro de séquence changé) bien avant d'y écrire le texte : Acrobat Reader l'écrit jusqu'à 1,3 s plus tard. Attendre le texte lui-même, puis que le presse-papiers ne bouge plus, avant de lire et de restaurer. Mesurer avec un script qui chronomètre la copie dans la vraie application plutôt que d'ajuster des délais au hasard. (#30)
### Synthèse (edge-tts)
- La liste des voix publiée est incomplète : fr-FR-DeniseNeural et fr-FR-HenriNeural n'y sont plus mais synthétisent. Ne pas rejeter une voix absente du catalogue, seulement un nom mal formé. (#5, #10)
- La synthèse va environ trois fois plus vite que la lecture, avec 2 à 3 s de latence : un segment long après un court laisse un silence. Faire grandir les segments progressivement. (#19)

### Détection de langue (lingua)
- Avec une seule langue active, la confiance vaut 0 : traiter ce cas à part. (#3)
- Les phrases courtes ou pleines de mots empruntés trompent la détection : seuil plus haut pour quitter la langue précédente (0,8), règle de l'alphabet pour les écritures propres à une langue. (#3, #12)
- Le module compilé embarque les modèles des 75 langues (291 Mo) ; recompiler lingua-rs avec seulement les options de langues utiles (55 Mo pour 12). Pas de sources sur PyPI : l'étiquette de lingua-rs dont `pyproject.toml` porte la version voulue. (#23)

### Audio (miniaudio)
- `PlaybackDevice.close()` attend le fil audio (jusqu'à environ 200 ms) : le fermer dans un fil à part pour un arrêt immédiat, et rendre du silence pour la pause. (#16)

- pyminiaudio oublie le générateur de son à chaque arrêt du périphérique, y compris quand miniaudio l'arrête puis le redémarre lui-même pour changer de sortie : redéfinir `_stop_callback`, et surveiller la date du dernier appel. `ma_device_stop` puis `ma_device_start` sur le pilote NULL reproduisent le cas sans matériel. (#35)
- Décodage d'un MP3 en flux : dr_mp3 relit la source avant chaque trame, même avec des octets en réserve. Lui donner une trame entière à la fois (144 octets à 48 kbit/s), après une amorce de trois trames ; une trame coupée le désynchronise. (#33)

### Interface (pystray, Tk, i18n)
- pystray choisit les arguments d'une action d'après `co_argcount` : un enveloppant à exactement deux arguments. (#7)
- Tk doit être créé, utilisé et libéré dans le même fil, sinon `Tcl_AsyncDelete` arrête le processus. (#18)
- Un test qui cherche `t("cle"` dans le code voit aussi les docstrings : ne pas y écrire cet appel. (#4)

### Application (états, journaux)
- Remplacer une lecture : détacher l'ancienne avant de l'annuler, sinon son rappel de fin affiche un état intermédiaire. Vérifier aussi les chemins « texte vide ». (#8, #9)
- `logging.basicConfig` dans `main` ajoute un gestionnaire console en plus de ceux de l'application : le réserver à la commande `--dire`. (#13)
- Dans un test de journalisation, choisir le gestionnaire par son type, pas par sa position. (#6)

### Empaquetage (PyInstaller)
- Exécutable fenêtré : `sys.stdout` et `sys.stderr` valent `None`, même redirigés ; une exception non rattrapée ouvre une boîte « Unhandled exception in script » qui bloque le processus (et donc un test). Rétablir les sorties pour la ligne de commande. (#21)
- Imports invisibles pour l'analyse : `_cffi_backend` (miniaudio), `pystray._win32`. Un `--diagnostic` qui charge chaque composant les révèle. (#22)
- Le nom affiché par Windows (démarrage, Gestionnaire des tâches) vient de `FileDescription` de la ressource de version de l'exécutable : avec `pythonw.exe`, c'est « Python ». (#11, #21)
- Bibliothèques LGPL remplaçables : `module_collection_mode={"module": "py"}` les livre en fichiers source. (#23)

### CI (GitHub Actions)
- Le job de tests n'installe pas les outils de construction : un test qui dépend de PyInstaller doit le vérifier. Tester localement dans un environnement qui ressemble à celui de la CI. (#27)
- La CI construit sur une machine propre, sans antivirus tiers : c'est la référence pour les constructions (lingua compilé, exécutable, plus tard l'installateur). (#24)

### Poste de développement et outils de Claude Code
- Les commandes Bash et PowerShell de Claude Code voient un %APPDATA%, un %LOCALAPPDATA% et un HKCU virtualisés : lancer l'application réelle dans le terminal de l'utilisateur. (#14)
- `run_in_terminal` refuse les caractères non ASCII et l'option `cwd` combinée à `tab_id`. (#15)
- Kaspersky bloque certains exécutables de compilation fraîchement créés (faux positif) : construire dans la CI plutôt que de toucher à l'antivirus. (#24, #25)
- Ne pas recloner un dépôt lourd : réutiliser le clone existant, ou passer par la CI. (#26)
- Supprimer un dossier peut-être utilisé (application lancée) : le renommer d'abord ; un `rmtree` direct le laisse à moitié effacé. (#28)
- Dans une session OpenCode, `OpenClipboard` est refusé en permanence (erreur 5) même sans autre application sur le presse-papiers : les 9 tests de `test_selection.py` échouent ; les lancer dans le terminal de l'utilisateur, sinon se fier à la CI. (#32)
- Une commande Bash qui ne rend rien : vérifier d'abord qu'elle n'attend pas l'entrée standard (`cat` sans fichier), et borner les tests avec `timeout`. (#34)
- Un formulaire intégré par un service tiers (HubSpot) n'apparaît ni dans une lecture de page sans navigateur ni dans le texte de la page : le lire en captures d'écran dans le navigateur intégré, sans rien remplir. (#29)

## Environnement

- **Poste** : Windows 11 Pro 10.0.26300, Kaspersky 21.27, Python 3.12.10 système (`C:\Program Files\Python312`), environnement `.venv` ; Rust 1.100 (installé par l'utilisateur).
- **Dépendances** : edge-tts 7.4.2, lingua-language-detector 2.2.0 (lingua-rs v1.8.0), miniaudio 1.73, pystray 0.19.5, Pillow 13.0.0, pywin32 312.
- **Construction** : seulement dans la CI GitHub Actions `windows-latest` (PyInstaller 6.22.3, maturin 1.16.0) ; le poste n'a besoin que de `gh` pour récupérer l'artefact.
- **Outils** : Claude Code dans l'application de bureau (Bash, PowerShell, terminal de l'utilisateur).

---

## Session du 2026-12-16 : étapes 0 à 6

Ce journal a été créé en cours de session : les entrées #1 à #27 sont reconstituées à partir de
la transcription. L'heure est celle de la première trace dans la transcription quand elle
est fiable ; sinon elle est marquée « heure non relevée ». À partir de #28, les entrées sont écrites au fil de l'eau.

### [2026-12-16 13:28] #1 : `OpenClipboard` refusé pendant les tests
- **Contexte** : étape 2, tests `windows` de capture de la sélection.
- **Symptôme** : `pywintypes.error: (5, 'OpenClipboard', 'Accès refusé.')`
- **Diagnostic** : aucun ; le même test passait peu après sans changement.
- **Cause** : *probable* : une autre application tenait le presse-papiers ouvert.
- **Résolution** : attente ; l'ouverture réessaie jusqu'à 20 fois (20 ms d'écart) dans `selection.ouvert`.
- **Statut** : contourné.
- **À retenir** : le presse-papiers est partagé ; ne jamais supposer qu'il est libre.

### [2026-12-16 16:20] #2 : Découpage en phrases cassé par « … » précédé d'une espace
- **Contexte** : étape 3, découpage du texte en phrases.
- **Symptôme** : une phrase terminée par un guillemet fermant « » » précédé d'une espace n'était pas coupée correctement (message exact non conservé).
- **Cause** : *certaine* : l'expression régulière de fin de phrase n'acceptait pas d'espace avant le guillemet fermant.
- **Résolution** : expression régulière corrigée, test ajouté.
- **Statut** : résolu.
- **À retenir** : la typographie française (espaces avant « : ; ! ? » ») casse les règles écrites pour l'anglais.

### [2026-12-16 16:21] #3 : Phrases françaises avec anglicismes lues en anglais
- **Contexte** : étape 3, contrôle manuel de la lecture trilingue.
- **Symptôme** : une phrase française riche en termes anglais basculait sur la voix anglaise.
- **Diagnostic** : non conservé dans la transcription.
- **Cause** : *certaine* : seuil unique de changement de langue trop bas.
- **Résolution** : hystérésis : 0,5 pour la première phrase, 0,8 pour quitter la langue de la phrase précédente (choix de l'utilisateur). Une seule langue active : confiance nulle, cas traité à part.
- **Statut** : résolu.
- **À retenir** : changer de voix coûte plus cher à l'oreille que garder la précédente ; favoriser la continuité.

### [2026-12-16 16:32] #4 : Test i18n trompé par une docstring
- **Contexte** : étape 4, test qui vérifie que chaque clé `t("…")` du code existe dans les catalogues.
- **Symptôme** : clé inconnue signalée alors qu'elle n'était utilisée que dans un exemple de docstring.
- **Cause** : *certaine* : le test parcourt le texte brut des fichiers.
- **Résolution** : docstring reformulée.
- **Statut** : résolu.
- **À retenir** : un test par recherche de texte voit aussi les commentaires.

### [2026-12-16 16:36] #5 : Voix par défaut absente de la liste publiée par Microsoft
- **Contexte** : étape 4, validation des voix des paramètres avec `edge_tts.list_voices()`.
- **Symptôme** : fr-FR-DeniseNeural refusée : la liste fr-FR ne contient plus que Yvette et Yves.
- **Diagnostic** : synthèse directe avec Denise et Henri : elles fonctionnent ; un nom inventé lève `ConnectionClosedBeforeAudio`.
- **Cause** : *certaine* : la liste publiée est incomplète.
- **Résolution** : on ne vérifie que la forme du nom ; l'utilisateur a gardé Denise après écoute.
- **Statut** : résolu.
- **À retenir** : un catalogue distant n'est pas une vérité ; tester le service lui-même.

### [2026-12-16 16:48] #6 : Test de rotation sur le mauvais gestionnaire
- **Contexte** : étape 5, test de la rotation des journaux (1 Mo, 2 anciens).
- **Symptôme** : le test lisait la taille d'un gestionnaire qui n'était pas le `RotatingFileHandler`.
- **Cause** : *certaine* : sélection par position dans la liste des gestionnaires.
- **Résolution** : sélection par type.
- **Statut** : résolu.
- **À retenir** : plusieurs gestionnaires coexistent sur un même journal ; ne pas dépendre de leur ordre.

### [2026-12-16 16:51] #7 : pystray et le nombre d'arguments des actions
- **Contexte** : étape 5, actions du menu de l'icône.
- **Symptôme** : non conservé ; le point a été établi en lisant le code de pystray.
- **Diagnostic** : pystray compte `co_argcount` de la fonction d'action pour choisir ses arguments.
- **Cause** : *certaine*.
- **Résolution** : enveloppant `appel(_icone, _entree)` à deux arguments exactement (`tray._appel`).
- **Statut** : résolu.
- **À retenir** : lire la source d'une bibliothèque quand son comportement dépend de l'introspection.

### [2026-12-16 16:54] #8 : État « prêt » affiché entre deux lectures
- **Contexte** : étape 5, nouvelle lecture lancée pendant qu'une autre joue.
- **Symptôme** : l'icône repassait brièvement au bleu « prêt ».
- **Cause** : *certaine* : le rappel de fin de l'ancienne lecture, annulée, émettait « prêt ».
- **Résolution** : détacher l'ancienne lecture avant de l'annuler ; seul le rappel de la lecture courante change l'état. Test d'abord.
- **Statut** : résolu.

### [2026-12-16, heure non relevée] #9 : État bloqué sur « lecture » après un texte vide
- **Contexte** : étape 5, « Lire le presse-papiers » avec un presse-papiers vide pendant une lecture.
- **Symptôme** : l'icône restait verte alors que plus rien ne jouait.
- **Cause** : *certaine* : le chemin « texte vide » annulait l'ancienne lecture sans émettre d'état.
- **Résolution** : émettre l'état dans ce chemin. Test d'abord.
- **Statut** : résolu.

### [2026-12-16 17:03] #10 : Voix Henri absente du menu
- **Contexte** : étape 5, contrôle manuel par l'utilisateur.
- **Symptôme** : « Pas de Henri dans la liste des voix FR ».
- **Cause** : *certaine* : le menu ne proposait que les voix du catalogue publié (voir #5).
- **Résolution** : `VOIX_ALTERNATIVES` (Henri, Guy, Hedi) toujours proposées avec la voix choisie et celle par défaut. Test d'abord.
- **Statut** : résolu.

### [2026-12-16 17:03] #11 : Démarrage automatique affiché sous le nom « Python »
- **Contexte** : étape 5, applications de démarrage du Gestionnaire des tâches.
- **Symptôme** : l'entrée s'appelait « Python ».
- **Cause** : *certaine* : la clé Run lançait `pythonw.exe -m say4win`, et Windows affiche la description de l'exécutable.
- **Résolution** : à l'étape 6, ressource de version de `say4win.exe` (voir #21) ; vérifié par l'utilisateur.
- **Statut** : résolu.

### [2026-12-16 17:04] #12 : Phrase arabe courte lue avec la mauvaise voix
- **Contexte** : étape 5, texte trilingue.
- **Symptôme** : une phrase arabe de moins de 20 caractères prenait la langue de la phrase précédente.
- **Cause** : *certaine* : les phrases courtes ne sont pas détectées et héritent de la langue voisine.
- **Résolution** : règle de l'alphabet (choix de l'utilisateur) : une phrase courte dans une écriture propre à une seule langue active (arabe, cyrillique, kana) prend cette langue. Test d'abord.
- **Statut** : résolu.

### [2026-12-16, heure non relevée] #13 : Journaux affichés en double dans la console
- **Contexte** : après l'étape 5, lancement de l'application dans un terminal.
- **Symptôme** : chaque message de journal apparaissait deux fois, et les INFO s'affichaient.
- **Cause** : *certaine* : `logging.basicConfig` dans `main` ajoutait un gestionnaire console en plus de celui de `journaux.configurer`.
- **Résolution** : `basicConfig` réservé à `--dire` (commit 6cb9cef). Test d'abord.
- **Statut** : résolu.

### [2026-12-16, heure non relevée] #14 : %APPDATA% et HKCU virtualisés dans les outils de Claude Code
- **Contexte** : contrôles des paramètres, des journaux et de la clé Run.
- **Symptôme** : fichiers et clés de registre écrits par l'application introuvables depuis les commandes de Claude Code, et inversement.
- **Cause** : *certaine* : les processus de l'outil voient une copie privée de ces emplacements.
- **Résolution** : l'application réelle est lancée dans le terminal de l'utilisateur (`run_in_terminal`) ; les journaux sont lus par leur chemin complet.
- **Statut** : contourné.
- **À retenir** : un contrôle manuel se fait dans l'environnement réel de l'utilisateur.

### [2026-12-16, heure non relevée] #15 : `run_in_terminal` refuse le non-ASCII
- **Contexte** : lancement de commandes dans le terminal de l'utilisateur.
- **Symptôme** : commande refusée avant d'être tapée (accents dans un argument) ; refus aussi de `cwd` avec `tab_id`.
- **Cause** : *certaine* : restriction de l'outil.
- **Résolution** : commandes en ASCII seulement, textes accentués dans des fichiers.
- **Statut** : contourné.

### [2026-12-16 17:18] #16 : Arrêt parfois au-delà de 200 ms
- **Contexte** : étape 5 bis, test « annuler pendant la pause coupe aussitôt ».
- **Symptôme** : `assert 0.21899999998277053 < 0.2`, deux échecs sur cinq exécutions.
- **Diagnostic** : mesure répétée de la durée d'annulation : 0,187 à 0,203 s même sans pause.
- **Cause** : *certaine* : `PlaybackDevice.close()` attend la fin du fil audio de miniaudio.
- **Résolution** : à l'annulation, silence immédiat et fermeture dans un fil à part ; arrêt mesuré à 0,0 s.
- **Statut** : résolu.
- **À retenir** : un test de temps qui passe « presque toujours » révèle un vrai problème de marge.

### [2026-12-16 17:20] #17 : Le panneau Tk volait le focus
- **Contexte** : étape 5 bis, affichage du panneau de lecture.
- **Symptôme** : au premier affichage, la fenêtre de travail perdait le focus (le Ctrl+C suivant serait parti au panneau).
- **Diagnostic** : `GetForegroundWindow()` avant et après l'affichage : « VOLÉ par panneau » au premier `deiconify`.
- **Cause** : *certaine* : `deiconify` active la fenêtre, même avec `WS_EX_NOACTIVATE`.
- **Résolution** : fenêtre affichée une fois hors de l'écran au démarrage, puis montrée et cachée par `SetWindowPos(HWND_TOPMOST, SWP_NOACTIVATE | SWP_SHOWWINDOW)` et `ShowWindow(SW_HIDE)`.
- **Statut** : résolu.

### [2026-12-16 17:22] #18 : Arrêt brutal `Tcl_AsyncDelete`
- **Contexte** : étape 5 bis, tests du panneau.
- **Symptôme** :
  ```
  Tcl_AsyncDelete: async handler deleted by the wrong thread
  Windows fatal exception: code 0x80000003
  ```
- **Cause** : *certaine* : l'objet Tk, créé dans le fil du panneau, était libéré par le ramasse-miettes dans un autre fil.
- **Résolution** : à la fin de la boucle Tk, références supprimées et `gc.collect()` dans le fil du panneau.
- **Statut** : résolu.

### [2026-12-16 17:41] #19 : Long silence après la première phrase
- **Contexte** : étape 5 bis, contrôle manuel sur un texte de 1117 caractères.
- **Symptôme** : la première phrase lue, puis un silence d'une vingtaine de secondes.
- **Diagnostic** : journal : « 1117 caractères, 2 segments » ; mesure de la synthèse : 21 s pour 1100 caractères, 3,9 s pour 70.
- **Cause** : *certaine* : tout le reste formait un seul segment, synthétisé bien après la fin de la première phrase.
- **Pistes écartées** : pause restée active, cause du silence (pas de trace de pause dans le journal).
- **Résolution** : segments progressifs : au plus deux fois le précédent, au moins 150 caractères, au plus 2000. Test d'abord.
- **Statut** : résolu.

### [2026-12-16 17:43] #20 : « Aucun texte sélectionné » par intermittence
- **Contexte** : étape 5 bis, contrôle manuel.
- **Symptôme** : journal « Aucune copie reçue : pas de sélection » alors qu'un texte était sélectionné ; non reproductible à volonté.
- **Diagnostic** : dans le Bloc-notes, Alt enfoncé puis relâché seul avant le Ctrl+C simulé : « PAS DE COPIE » à chaque fois ; avec une touche neutre pendant l'appui : copie à chaque fois.
- **Cause** : *certaine* : Échap est avalé par le raccourci ; si Alt est relâché avant Échap, la fenêtre voit un Alt seul et active sa barre de menu.
- **Résolution** : `hotkey.masquer_modificateurs` envoie `vkE8` dès la réception de WM_HOTKEY si Alt ou Windows est tenu. Test d'abord.
- **Statut** : résolu.
- **À retenir** : un bogue intermittent lié au clavier dépend souvent de l'ordre de relâchement des touches.

### [2026-12-16 18:08] #21 : Exécutable fenêtré bloqué sur `--version`
- **Contexte** : étape 6, premier essai de `say4win.exe --version`.
- **Symptôme** : la commande ne rendait jamais la main.
- **Diagnostic** : `Get-Process say4win` : titre de fenêtre « Unhandled exception in script ». Après redirection des sorties : `ModuleNotFoundError: No module named '_cffi_backend'` (voir #22).
- **Cause** : *certaine* : en mode fenêtré, PyInstaller affiche l'exception dans une boîte modale ; de plus `sys.stdout` y vaut `None` même redirigé, donc `print` échoue (reproduit par un test).
- **Résolution** : `retablir_sorties()` (sortie redirigée, sinon console du parent, sinon nul) quand des arguments sont donnés ; ressource de version (`FileDescription` « say4win »).
- **Statut** : résolu.
- **À retenir** : lancer un exécutable fenêtré dans un test toujours avec un délai maximal.

### [2026-12-16 18:10] #22 : `_cffi_backend` absent de l'exécutable
- **Contexte** : étape 6.
- **Symptôme** : `ModuleNotFoundError: No module named '_cffi_backend'` à l'import de miniaudio.
- **Cause** : *certaine* : miniaudio charge ce module binaire d'une façon que l'analyse de PyInstaller ne voit pas.
- **Résolution** : `hiddenimports=["pystray._win32", "_cffi_backend"]` ; option `--diagnostic` qui charge chaque composant, testée sur l'exécutable.
- **Statut** : résolu.

### [2026-12-16 18:25] #23 : 339 Mo dont 291 Mo pour lingua
- **Contexte** : étape 6, remarque de l'utilisateur sur la taille.
- **Diagnostic** : `du -sm _internal/*` : `lingua.cp312-win_amd64.pyd` 291 Mo, le reste 48 Mo. Tailles des modèles dans lingua-rs : 302 Mo pour 75 langues, 55 Mo pour les 12 du menu.
- **Pistes écartées** : sources sur PyPI (`No matching distribution found for lingua-language-detector==2.2.0` avec `--no-binary`) ; remplacement par fastText (plus petit mais détection moins fiable sur phrases courtes, refusé par l'utilisateur).
- **Résolution** : lingua-rs v1.8.0 (son `pyproject.toml` porte la version 2.2.0), compilé avec maturin `--no-default-features --features python,…,<12 langues>` ; extensions inutiles de Pillow et fuseaux de Tcl exclus. Résultat : 91 Mo.
- **Statut** : résolu.

### [2026-12-16 18:58] #24 : Kaspersky bloque la compilation Rust de lingua
- **Contexte** : étape 6, compilation de lingua sur le poste.
- **Symptôme** :
  ```
  error: failed to run custom build command for `windows_x86_64_msvc v0.52.6`
  could not execute process `...\windows_x86_64_msvc\...\out\build_script_build` (never executed)
  Accès refusé. (os error 5)
  ```
- **Diagnostic** : même échec dans le terminal de l'utilisateur, donc pas l'isolement de l'outil ; droits NTFS normaux (`icacls`) ; lancement direct : « le fichier est utilisé par un autre processus » ; Kaspersky présent dans le journal Code Integrity ; seul ce programme est bloqué, les autres scripts de compilation passent.
- **Cause** : *probable* : faux positif de Kaspersky sur ce petit exécutable non signé.
- **Pistes écartées** : supprimer le dossier pour forcer une recompilation (même blocage).
- **Résolution** : compilation dans la CI, roue publiée en artefact (`lingua-roue`) et réutilisée localement (`gh run download --name lingua-roue --dir build`).
  Mise à jour du 2026-12-16 (étape 7) : les constructions se font désormais seulement dans la CI ; l'artefact `lingua-roue` est retiré, le poste télécharge l'application ou l'installateur avec `installer/recuperer.py`.
- **Statut** : contourné.
- **À retenir** : ne pas modifier l'antivirus de l'utilisateur ; déplacer la construction sur une machine propre.

### [2026-12-16 18:56] #25 : Dossier impossible à renommer pendant la compilation
- **Contexte** : étape 6, renommage de `build/lingua-rs` après l'échec de #24.
- **Symptôme** : `mv: cannot move 'build/lingua-rs' to 'build/lingua-rs-v1.8.0': Permission denied`
- **Diagnostic** : aucun processus cargo ou rustc en cours ; un `Rename-Item` PowerShell a réussi quelques minutes plus tard.
- **Cause** : *probable* : un fichier encore ouvert par l'antivirus (voir #24).
- **Résolution** : nouvel essai plus tard.
- **Statut** : contourné.
- **À retenir** : ne pas enchaîner d'autres commandes après un `mv` sans `&&` strict : ici un clonage de 469 Mo est reparti en double.

### [2026-12-16, heure non relevée] #26 : Clonage de lingua-rs très lent
- **Contexte** : étape 6.
- **Symptôme** : clonage `--depth 1` de plus de 5 minutes (469 Mo, modèles des 75 langues) ; un second clonage n'avait récupéré que 146 Mo en 10 minutes.
- **Cause** : *certaine* : taille du dépôt.
- **Résolution** : second clonage arrêté, premier clone réutilisé ; la CI clone de son côté.
- **Statut** : contourné.

### [2026-12-16 19:04] #27 : Test des licences en échec sur la CI seulement
- **Contexte** : étape 6, premier push de l'empaquetage.
- **Symptôme** : `FileNotFoundError: ... test_copier_licences0\licenses\pyinstaller`
- **Diagnostic** : le job `tests` n'installe que l'extra `dev`, sans PyInstaller ; en local, PyInstaller était installé dans `.venv`.
- **Cause** : *certaine*.
- **Résolution** : licence de PyInstaller exigée seulement s'il est installé (toujours dans l'application construite) ; suite vérifiée avec et sans PyInstaller.
- **Statut** : résolu.
- **À retenir** : la CI teste dans un environnement plus pauvre que le poste ; c'est son intérêt.

### [2026-12-16 19:23] #28 : Dossier de l'application à moitié supprimé par le script de récupération
- **Contexte** : étape 6, premier essai de `installer/recuperer.py` pendant que `say4win.exe` tournait pour un contrôle manuel.
- **Symptôme** : `PermissionError: [WinError 5] Accès refusé: '...\dist\say4win\_internal\aiohttp\_websocket\mask.cp312-win_amd64.pyd'`
- **Diagnostic** : `shutil.rmtree` supprime fichier par fichier : il avait déjà effacé une partie du dossier avant de buter sur un module chargé par l'application.
- **Cause** : *certaine* : Windows interdit de supprimer un fichier ouvert, mais pas les autres.
- **Résolution** : renommer d'abord le dossier (Windows refuse le renommage en bloc si un fichier est ouvert, rien n'est perdu), télécharger, puis supprimer l'ancien ; message « Quitter say4win… ». Test d'abord ; application arrêtée et dossier retéléchargé.
- **Statut** : résolu.
- **À retenir** : sous Windows, tester qu'un dossier est libre en le renommant avant de le supprimer.

**Bilan** : l'application fonctionne de bout en bout jusqu'à l'exécutable de 91 Mo, construit par la CI ; les constructions se font désormais seulement dans la CI (outils de construction retirés du poste). Points fragiles : la compilation locale de lingua (antivirus), les tests `windows` qui dépendent du presse-papiers réel, et la liste des voix de Microsoft qui peut encore changer.

## Session du 2026-12-16 (soir) : étapes 7 à 10

### [2026-12-16 21:13] #29 : Formulaire de SignPath illisible hors navigateur
- **Contexte** : étape 10, préparation de la demande à SignPath Foundation.
- **Symptôme** : la page https://signpath.org/apply ne renvoie que son titre, « Apply for a free SignPath.io subscription », par une lecture sans navigateur comme par le texte de la page dans le navigateur intégré ; l'adresse directe du formulaire répond « This page can only be accessed within an iframe » (HTTP 403).
- **Diagnostic** : le formulaire est un module HubSpot chargé dans une iframe d'un autre domaine (`js-eu1.hsforms.net`), refusé hors de la page qui l'intègre et invisible au texte de la page.
- **Cause** : *certaine*.
- **Pistes écartées** : lecture sans navigateur ; ouverture directe de l'iframe (403).
- **Résolution** : captures d'écran successives de la page dans le navigateur intégré, en faisant défiler, sans rien saisir ; champs relevés dans `installer/signpath/DEMANDE.md`.
- **Statut** : contourné.
- **À retenir** : pour lire un formulaire tiers intégré, passer directement aux captures d'écran.

**Bilan** : installateur (étape 7), mises à jour (étape 8) et première publication 0.1.0 (étape 9) faits ; la signature (étape 10) est préparée et attend le dépôt de la demande par l'auteur. Un seul incident non évident sur ces étapes, signe que les règles du journal (constructions dans la CI, terminal de l'utilisateur pour l'application réelle) ont évité les pièges déjà rencontrés.

## Session du 2026-12-17 : retours après 0.1.1

### [2026-12-17 07:44] #30 : « Aucun texte sélectionné » dans Acrobat Reader
- **Contexte** : après la publication de 0.1.1, l'utilisateur constate l'alerte dans la plupart des cas avec Acrobat Reader (Acrobat DC), jamais avec PDF Gear ni les autres applications.
- **Symptôme** : dans le journal, tantôt `Sélection capturée : 0 caractères`, tantôt `Aucune copie reçue : pas de sélection`, suivis de `Signalement : selection_vide` ; l'application n'était pas journalisée.
- **Diagnostic** : script de mesure lancé dans le terminal de l'utilisateur, qui attend qu'Acrobat (`Acrobat.exe`, classe `AcrobatSDIWindow`) soit au premier plan puis envoie 12 Ctrl+C, instantanés ou tenus 30 ms, en chronométrant le presse-papiers. Résultats : pendant environ 30 s, aucune copie du tout, quel que soit l'envoi ; ensuite une copie signalée à 156 ms dont le texte n'arrive qu'à 1 344 ms, puis des copies rapides (32 à 125 ms), y compris avec l'envoi instantané.
- **Cause** : *certaine* pour « 0 caractères » : Acrobat change le presse-papiers puis n'écrit le texte que jusqu'à 1,3 s plus tard, alors que say4win lisait 50 ms après le premier changement. *Probable* pour « Aucune copie reçue » : Acrobat ignore Ctrl+C par moments (focus clavier hors du document), non prouvé.
- **Pistes écartées** : vitesse de l'envoi de Ctrl+C (l'envoi instantané fonctionne) ; touches de modification encore tenues (déjà attendues).
- **Résolution** : la capture attend le texte lui-même jusqu'à 2 s après le début de la copie, puis 100 ms de calme du presse-papiers avant de lire et de restaurer ; début de copie attendu 0,8 s au lieu de 0,4 s ; classe de la fenêtre journalisée avec chaque résultat (jamais le titre, PRIVACY.md mis à jour). Tests d'abord (texte écrit 0,6 s après le début de la copie ; classe journalisée).
- **Statut** : résolu pour « 0 caractères » ; « Aucune copie reçue » à surveiller grâce à la classe journalisée.
- **À retenir** : le premier changement du presse-papiers ne veut pas dire que le texte est là.

### [2026-12-17 08:04] #31 : Vérification de mise à jour muette puis coupée
- **Contexte** : contrôle après les publications 0.1.1 et 0.1.2 : recherche puis téléchargement réel de l'installateur depuis GitHub, en Python dans l'outil Bash.
- **Symptôme** : aucune sortie, puis `Exit code 124` (commande arrêtée par `timeout 180`) ; plus tôt, la même vérification en arrière-plan était restée muette jusqu'à son arrêt.
- **Diagnostic** : relance avec `python -u` et des durées affichées : recherche en 1,4 s, téléchargement des 38 Mo en 135 s (environ 290 Ko/s), empreinte valide.
- **Cause** : *certaine* : débit lent ce matin ; la sortie de Python, mise en tampon, ne montrait pas que la recherche avait déjà réussi.
- **Résolution** : `python -u`, durées affichées, délai de 5 minutes.
- **Statut** : contourné.
- **À retenir** : pour une commande longue, `python -u` et des étapes chronométrées ; sinon un arrêt par délai efface tout ce qui a déjà réussi.

## Session du 2026-12-17 : étape 11 (installateurs Intel et ARM64)

### [2026-12-17 09:05] #32 : `OpenClipboard` refusé dans tous les tests de `test_selection.py`
- **Contexte** : étape 11, suite de tests par défaut lancée depuis OpenCode avant tout changement, puis après.
- **Symptôme** : 9 erreurs (aucune réussite) dans `tests/test_selection.py` : `pywintypes.error: (5, 'OpenClipboard', 'Accès refusé.')` ; les 374 autres tests passent. Même résultat sur l'arbre propre (commit cdf2bd9).
- **Diagnostic** : `win32clipboard.OpenClipboard()` seul échoue de la même façon ; `GetOpenClipboardWindow` ne trouve aucune fenêtre qui le tiendrait ; le processus est bien dans la session 1, station `WinSta0`, sous le compte de l'utilisateur.
- **Cause** : *probable* : le processus lancé par l'outil n'a pas le droit de lire le presse-papiers (restriction d'interface du processus), comme le HKCU et le %APPDATA% virtualisés de l'entrée #14. Pas l'entrée #1 (une autre application qui tient le presse-papiers) : ici l'échec est permanent.
- **Pistes écartées** : presse-papiers tenu par une autre application (aucune fenêtre ne le tient) ; régression du code (même échec sur l'arbre propre).
- **Résolution** : tests `windows` de capture lancés par la CI (qui passe) ; les 374 autres tests lancés en local avec `--deselect tests/test_selection.py`.
- **Statut** : contourné.
- **À retenir** : dans une session OpenCode, ne pas compter sur le presse-papiers réel ; la CI est la référence pour `test_selection.py`, ou le terminal de l'utilisateur.

**Bilan** : étape 11 faite : la CI construit et teste un installateur Intel et un installateur ARM64 (Windows ARM natif, installation et désinstallation réelles), publiés ensemble dans une seule *Release*. Aucun incident sur l'ARM lui-même : lingua, PyInstaller et Inno Setup ont marché du premier coup sur `windows-11-arm`. Reste à essayer la version ARM sur un PC physique.

## Session du 2026-12-29 : étape 12 (latence du premier son)

### [2026-12-29 08:40] #33 : Le décodage en flux attend la suite au lieu de rendre le son déjà reçu
- **Contexte** : étape 12, lecture en flux avec `miniaudio.stream_any` et une source qui bloque en attendant les octets du réseau.
- **Symptôme** : avec la moitié du MP3 reçue (0,9 s de son), aucun échantillon rendu ; puis, en lisant 144 octets à la fois sans amorce, `miniaudio.DecodeError: ('failed to init decoder', -203)` selon le découpage ; enfin, nombre d'échantillons variable quand un morceau reçu coupait une trame.
- **Diagnostic** : scripts qui comptent les octets lus et le son rendu pour plusieurs tailles d'amorce et de lecture, avec comparaison échantillon par échantillon au décodage d'un bloc.
- **Cause** : *certaine* pour l'attente : le décodeur relance une lecture avant chaque trame tant que sa réserve n'est pas pleine ; si une lecture lui donne tout ce qui est arrivé, la suivante bloque. *Probable* pour l'ouverture : la première lecture de 10 octets décale les suivantes et le décodeur ne voit que des trames coupées.
- **Pistes écartées** : verrou global de Python tenu pendant l'attente (`Condition.wait_for` le libère) ; lenteur du décodage.
- **Résolution** : amorce de trois trames, puis lectures alignées d'une trame entière. Échantillons identiques à ceux du décodage d'un bloc, sauf les 48 ms de silence d'en-tête, retirées. Tests avec quatre découpages.
- **Statut** : résolu.
- **À retenir** : pour un décodeur alimenté en flux, mesurer le retard entre octets donnés et son rendu, et comparer à un décodage de référence.

### [2026-12-29 08:40] #34 : Commande bloquée prise pour un test bloqué
- **Contexte** : étape 12, écriture des tests par un script Python dans l'outil Bash, suivie de pytest.
- **Symptôme** : aucune sortie, commande passée en arrière-plan après 120 s.
- **Diagnostic** : `git diff --stat` vide : les tests n'avaient même pas été écrits.
- **Cause** : *certaine* : un `cat > /dev/null` resté en tête de commande attendait l'entrée standard.
- **Pistes écartées** : test asyncio qui attend sans fin (première hypothèse, fausse).
- **Résolution** : commande arrêtée, script relancé sans cette ligne, pytest borné par `timeout`.
- **Statut** : résolu.
- **À retenir** : vérifier l'effet de la première étape d'une commande avant d'accuser la dernière.

**Bilan** : la latence du premier son est réduite d'environ 0,6 s en médiane par la lecture en flux ; l'essentiel du délai restant est la réponse du service. Reste l'écoute dans l'application réelle.

### [2026-12-29 09:03] #35 : Son coupé au changement de sortie, panneau toujours en lecture
- **Contexte** : étape 12, défaut relevé par l'utilisateur après 0.1.2 : écouteurs branchés, écran HDMI ou casque Bluetooth allumé pendant une lecture.
- **Symptôme** : le son se coupe, le panneau reste en lecture, aucune erreur dans le journal de l'application.
- **Diagnostic** : lecture du code de pyminiaudio : `_stop_callback` met `callback_generator` à `None`. Test qui appelle `ma_device_stop` puis `ma_device_start` pendant une lecture sur le pilote NULL : la lecture ne finit jamais (`TimeoutError`).
- **Cause** : *certaine* pour le mécanisme (reproduit) : après un arrêt suivi d'un redémarrage, le périphérique joue du silence et la fin du son n'est jamais signalée. *Probable* que ce soit ce que fait miniaudio au changement de sortie (son code C n'a pas été relu, pas encore d'essai avec un vrai appareil).
- **Pistes écartées** : aucune.
- **Résolution** : classe `Peripherique` qui garde le générateur à l'arrêt ; surveillance qui rouvre la sortie si elle ne demande plus rien depuis 1 s, et abandonne après 10 s sans sortie. Vérifié aussi sur WASAPI avec du silence.
- **Statut** : résolu, essai avec de vrais appareils à faire.
- **À retenir** : un rappel de fin qui dépend du périphérique doit être doublé d'une surveillance.

**Bilan** (suite) : changement de sortie audio corrigé et fenêtre de mise à jour ajoutée ; les deux attendent un essai réel.
