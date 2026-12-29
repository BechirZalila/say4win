"""Assemblage de l'application : instance unique, bascule lecture/arrêt, boucle asyncio,
paramètres rechargés à chaud, icône et menu."""

import asyncio
import concurrent.futures
import dataclasses
import logging
import sys
import threading
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import win32api
import win32event
import winerror

from say4win import menu
from say4win.i18n import choisir_langue, definir_langue, t
from say4win.langues import Detecteur, segmenter
from say4win.parametres import Chargement, Parametres, charger, chemin_par_defaut, ecrire
from say4win.voix import Voix

journal = logging.getLogger(__name__)

NOM_MUTEX = "Local\\say4win-instance-unique"


class DejaLance(RuntimeError):
    """Une autre instance de say4win tourne déjà dans la session."""


class InstanceUnique:
    """Mutex nommé tenu pendant toute la vie de l'application."""

    def __init__(self, nom: str = NOM_MUTEX):
        self.poignee = win32event.CreateMutex(None, False, nom)
        if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
            self.liberer()
            raise DejaLance(nom)

    def liberer(self) -> None:
        if self.poignee:
            self.poignee.Close()
            self.poignee = None


class BoucleDeFond:
    """Boucle asyncio dans un fil dédié, où tournent synthèse et lecture."""

    def __init__(self):
        self.boucle = asyncio.new_event_loop()
        self._fil = threading.Thread(target=self.boucle.run_forever, name="asyncio", daemon=True)
        self._fil.start()

    def soumettre(self, coroutine: Awaitable[None]) -> concurrent.futures.Future:
        return asyncio.run_coroutine_threadsafe(coroutine, self.boucle)

    def fermer(self) -> None:
        """Annule les lectures en cours (le son est coupé), puis arrête la boucle."""

        async def annuler_tout() -> None:
            taches = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
            for tache in taches:
                tache.cancel()
            await asyncio.gather(*taches, return_exceptions=True)

        try:
            self.soumettre(annuler_tout()).result(5)
        finally:
            self.boucle.call_soon_threadsafe(self.boucle.stop)
            self._fil.join(5)
            self.boucle.close()


class Bascule:
    """Un appui lit la sélection ; un appui pendant la lecture l'arrête.

    Appelée depuis le fil du raccourci, de l'icône et du panneau : un verrou les sépare.
    `sur_etat` reçoit `attente` (appui reçu, capture en cours), `lecture`, `fin` (lecture
    terminée), `arret` (arrêt, ou rien à lire) ou `erreur`.
    """

    def __init__(
        self,
        capturer: Callable[[], str | None],
        lire_texte: Callable[[str], Awaitable[None]],
        soumettre: Callable[[Awaitable[None]], concurrent.futures.Future],
        signaler: Callable[..., None] = lambda *_, **__: None,
        sur_etat: Callable[[str], None] = lambda _statut: None,
    ):
        self.capturer = capturer
        self.lire_texte = lire_texte
        self.soumettre = soumettre
        self.signaler = signaler
        self.sur_etat = sur_etat
        self._lecture: concurrent.futures.Future | None = None
        self._verrou = threading.RLock()

    @property
    def en_lecture(self) -> bool:
        return self._lecture is not None and not self._lecture.done()

    def appui(self) -> str:
        """Renvoie ce qui a été fait : `arret`, `vide`, `erreur` ou `lecture`."""
        with self._verrou:
            if self.arreter():
                return "arret"
            # Retour immédiat à l'utilisateur (panneau) avant la capture et la synthèse.
            self.sur_etat("attente")
            try:
                texte = self.capturer()
            except Exception as erreur:
                # Presse-papiers tenu par une autre application, en général : l'appui est
                # perdu, mais l'application doit continuer à écouter le raccourci.
                journal.warning("Capture impossible : %r", erreur)
                self.signaler("presse_papiers_indisponible", erreur)
                self.sur_etat("arret")
                return "erreur"
            return self.lancer(texte)

    def lancer(self, texte: str | None) -> str:
        """Lit `texte` (en arrêtant la lecture en cours) ; renvoie `vide` ou `lecture`."""
        with self._verrou:
            # L'ancienne lecture est détachée avant d'être annulée : son rappel de fin ne
            # fera pas repasser l'état à « arret » avant la nouvelle.
            ancienne, self._lecture = self._lecture, None
            if ancienne is not None and not ancienne.done():
                ancienne.cancel()
                journal.info("Lecture remplacée")
            if not texte or not texte.strip():
                self.sur_etat("arret")
                self.signaler("selection_vide", None)
                return "vide"
            lecture = self.soumettre(self.lire_texte(texte))
            self._lecture = lecture
            self.sur_etat("lecture")
            lecture.add_done_callback(self._fin)
            return "lecture"

    def arreter(self) -> bool:
        """Arrête la lecture en cours ; renvoie False s'il n'y en avait pas."""
        with self._verrou:
            if not self.en_lecture:
                return False
            self._lecture.cancel()
            journal.info("Lecture arrêtée")
            return True

    def _fin(self, lecture: concurrent.futures.Future) -> None:
        erreur = None if lecture.cancelled() else lecture.exception()
        if erreur is not None:
            journal.error("Échec de la lecture : %r", erreur)
            self.signaler("echec_lecture", erreur)
        # Une lecture remplacée par une autre ne change pas l'état affiché.
        if lecture is self._lecture:
            if erreur is not None:
                self.sur_etat("erreur")
            else:
                self.sur_etat("arret" if lecture.cancelled() else "fin")


def message(code: str, erreur: BaseException | None = None, **valeurs: object) -> str:
    """Texte traduit d'un signalement de l'application."""
    if code == "echec_lecture":
        voix = getattr(erreur, "voix", None)
        if voix:
            return t("notif.synthese_impossible", voix=voix)
        return t("notif.echec_lecture", detail=erreur)
    messages = {
        "selection_vide": lambda: t("notif.selection_vide"),
        "presse_papiers_indisponible": lambda: t("notif.presse_papiers_indisponible"),
        "parametres_illisibles": lambda: t("notif.parametres_illisibles", **valeurs),
        "parametres_invalides": lambda: t("notif.parametres_invalides", **valeurs),
        "parametres_recharges": lambda: t("notif.parametres_recharges"),
        "raccourci_change": lambda: t("notif.raccourci_change", **valeurs),
        "raccourci_conserve": lambda: t("notif.raccourci_conserve", **valeurs),
        "raccourci_pris": lambda: t("notif.raccourci_pris", **valeurs),
        "maj_disponible": lambda: t("notif.maj_disponible", **valeurs),
        "maj_a_jour": lambda: t("notif.maj_a_jour", **valeurs),
        "maj_echec": lambda: t("notif.maj_echec"),
        "maj_telechargement": lambda: t("notif.maj_telechargement", **valeurs),
        "maj_corrompue": lambda: t("notif.maj_corrompue"),
        "maj_impossible": lambda: t("notif.maj_impossible", detail=erreur),
    }
    return messages[code]() if code in messages else code


@dataclass(frozen=True)
class Reglages:
    """Ce dont une lecture a besoin, remplacé d'un bloc à chaque rechargement."""

    detecteur: Detecteur
    voix: dict[str, str]
    debit: str


def reglages_depuis(parametres: Parametres, voix_unique: str | None = None) -> Reglages:
    """`voix_unique` (option --voix) impose la même voix à toutes les langues."""
    if voix_unique is None:
        voix = {code: parametres.voix[code] for code in parametres.langues}
    else:
        voix = {code: voix_unique for code in parametres.langues}
    return Reglages(Detecteur(parametres.langues), voix, parametres.debit)


def preparer(texte: str, detecteur: Detecteur, voix: dict[str, str]) -> list[tuple[str, str]]:
    """Segments `(texte, voix)` à lire. Seuls la longueur et les langues sont journalisées."""
    segments = segmenter(texte, detecteur)
    journal.info(
        "Lecture : %d caractères, %d segments, langues %s",
        len(texte),
        len(segments),
        ",".join(code for _, code in segments),
    )
    return [(morceau, voix[code]) for morceau, code in segments]


class Rechargeur:
    """Paramètres courants, relus quand le fichier change (CONCEPTION.md, 4.7)."""

    def __init__(
        self,
        chemin: Path,
        *,
        signaler: Callable[..., None],
        changer_raccourci: Callable[[str], concurrent.futures.Future] | None = None,
        voix_unique: str | None = None,
        raccourci_impose: bool = False,
    ):
        self.sur_changement: Callable[[], None] = lambda: None
        self.apres_ecriture: Callable[[], None] = lambda: None
        self.chemin = chemin
        self.signaler = signaler
        self.changer_raccourci = changer_raccourci
        self.voix_unique = voix_unique
        self.raccourci_impose = raccourci_impose
        self.parametres = Parametres()
        self.reglages = reglages_depuis(self.parametres, voix_unique)
        self._appliquer(charger(chemin), premier=True)

    def _appliquer(self, chargement: Chargement, *, premier: bool) -> None:
        if chargement.illisible:
            self.signaler("parametres_illisibles", chemin=self.chemin)
            if not premier:
                return  # fichier en cours d'écriture ou cassé : on garde l'existant
        ancien = self.parametres
        nouveau = chargement.parametres
        definir_langue(choisir_langue(nouveau.interface))
        if chargement.invalides:
            self.signaler("parametres_invalides", champs=", ".join(chargement.invalides))
        self.reglages = reglages_depuis(nouveau, self.voix_unique)
        self.parametres = nouveau
        self.sur_changement()
        if premier or self.raccourci_impose or nouveau.raccourci == ancien.raccourci:
            return
        if self.changer_raccourci is not None:
            futur = self.changer_raccourci(nouveau.raccourci)
            futur.add_done_callback(
                lambda f: self._raccourci_change(f, nouveau.raccourci, ancien.raccourci)
            )

    def _raccourci_change(self, futur: concurrent.futures.Future, nouveau: str, ancien: str):
        erreur = futur.exception()
        if erreur is None:
            self.signaler("raccourci_change", raccourci=nouveau)
        else:
            journal.warning("Changement de raccourci impossible : %r", erreur)
            self.signaler("raccourci_conserve", nouveau=nouveau, ancien=ancien)
        self.sur_changement()

    def recharger(self) -> None:
        journal.info("Paramètres modifiés, rechargement")
        self._appliquer(charger(self.chemin), premier=False)
        self.signaler("parametres_recharges")

    def modifier(self, **changements: object) -> None:
        """Change des paramètres depuis le menu : écrit le fichier et applique tout de
        suite, sans attendre la surveillance du fichier."""
        nouveau = dataclasses.replace(self.parametres, **changements)
        ecrire(nouveau, self.chemin)
        self.apres_ecriture()
        self._appliquer(Chargement(nouveau), premier=False)


class Controleur:
    """Actions du menu de l'icône et état affiché (voir `menu.Actions`)."""

    def __init__(
        self,
        rechargeur: Rechargeur,
        bascule: Bascule,
        *,
        lire_presse_papiers: Callable[[], str | None],
        demarrage,
        ouvrir_parametres: Callable[[], None],
        ouvrir_journaux: Callable[[], None],
        a_propos: Callable[[], None],
        quitter: Callable[[], None],
        raccourci: Callable[[], str],
        raccourci_actif: Callable[[], bool] = lambda: True,
        sortie=None,
        mises_a_jour=None,
    ):
        self.rechargeur = rechargeur
        self.bascule = bascule
        self._lire_presse_papiers = lire_presse_papiers
        self.demarrage = demarrage
        self.ouvrir_parametres = ouvrir_parametres
        self.ouvrir_journaux = ouvrir_journaux
        self.a_propos = a_propos
        self.quitter = quitter
        self._raccourci = raccourci
        self._raccourci_actif = raccourci_actif
        self.sortie = sortie
        self.mises_a_jour = mises_a_jour
        """`mises_a_jour.Service` (None : fonction absente, en test)."""
        self.publication = None
        self._notifiees: set[str] = set()
        self.en_fond: Callable[[Callable[[], None]], None] = lambda fonction: threading.Thread(
            target=fonction, name="mises-a-jour", daemon=True
        ).start()
        self.creer_fenetre_maj: Callable[[str, Callable[[], None]], object] | None = None
        """Fabrique de `progression.FenetreMiseAJour` (None : notification seulement)."""
        self._fenetre_maj = None
        self._annulation_maj: threading.Event | None = None
        self._verrou_maj = threading.Lock()
        self.panneau = None
        self._appui: float | None = None
        self.statut = "pret"
        self.voix_connues: Sequence[Voix] = ()
        self.afficher: Callable[[menu.Etat], None] = lambda _etat: None

    def etat(self) -> menu.Etat:
        statut = self.statut
        if statut == "pret" and not self._raccourci_actif():
            statut = "erreur"
        return menu.Etat(
            parametres=self.rechargeur.parametres,
            raccourci=self._raccourci(),
            statut=statut,
            voix_connues=self.voix_connues,
            demarrage_actif=self.demarrage.est_active(),
            mise_a_jour=self.publication.version if self.publication else None,
        )

    def rafraichir(self) -> None:
        try:
            self.afficher(self.etat())
        except Exception:
            journal.exception("Mise à jour du menu impossible")

    STATUTS = {"attente": "lecture", "lecture": "lecture", "fin": "pret", "arret": "pret"}

    def sur_etat(self, etat: str) -> None:
        """État de la bascule : statut de l'icône, panneau et pause."""
        if etat == "attente":
            self._appui = time.monotonic()
        if etat in ("attente", "lecture"):
            if etat == "attente" and self.sortie is not None:
                self.sortie.reprendre()  # une nouvelle lecture ne commence pas en pause
            if self.panneau is not None and self.rechargeur.parametres.panneau:
                self.panneau.montrer()
        elif self.panneau is not None:
            self.panneau.fermer(1.0 if etat == "fin" else 0.0)
            if self.sortie is not None:
                self.sortie.reprendre()
        self.statut = self.STATUTS.get(etat, etat)
        self.rafraichir()

    def son_commence(self) -> None:
        """Premier son d'un segment (fil audio) : le panneau passe à l'animation de lecture.
        Le délai depuis l'appui est journalisé (critère d'acceptation 1)."""
        appui, self._appui = self._appui, None
        if appui is not None:
            journal.info("Premier son %d ms après l'appui", (time.monotonic() - appui) * 1000)
        if self.panneau is not None:
            self.panneau.jouer()

    def basculer_pause(self) -> None:
        if self.sortie is None or not self.bascule.en_lecture:
            return
        if self.sortie.en_pause:
            self.sortie.reprendre()
        else:
            self.sortie.pause()
        if self.panneau is not None:
            self.panneau.pause(self.sortie.en_pause)

    def memoriser_position(self, x: int, y: int) -> None:
        self.rechargeur.modifier(panneau_position=(x, y))

    def basculer_panneau(self) -> None:
        self.rechargeur.modifier(panneau=not self.rechargeur.parametres.panneau)

    def definir_voix_connues(self, voix: Sequence[Voix]) -> None:
        self.voix_connues = voix
        self.rafraichir()

    # Actions du menu

    def lire_presse_papiers(self) -> None:
        try:
            texte = self._lire_presse_papiers()
        except Exception as erreur:
            journal.warning("Lecture du presse-papiers impossible : %r", erreur)
            self.bascule.signaler("presse_papiers_indisponible", erreur)
            return
        self.bascule.lancer(texte)

    def arreter(self) -> None:
        self.bascule.arreter()

    def choisir_voix(self, code: str, nom: str) -> None:
        voix = dict(self.rechargeur.parametres.voix) | {code: nom}
        self.rechargeur.modifier(voix=voix)

    def basculer_langue(self, code: str) -> None:
        p = self.rechargeur.parametres
        if code in p.langues:
            if len(p.langues) > 1:
                self.rechargeur.modifier(langues=tuple(c for c in p.langues if c != code))
            return
        nom = menu.voix_pour_activer(code, p, self.voix_connues)
        if nom is not None:
            self.rechargeur.modifier(langues=(*p.langues, code), voix=dict(p.voix) | {code: nom})

    def choisir_debit(self, debit: str) -> None:
        self.rechargeur.modifier(debit=debit)

    def basculer_demarrage(self) -> None:
        actif = self.demarrage.definir(not self.demarrage.est_active())
        self.rechargeur.modifier(demarrage_auto=actif)

    # Mises à jour (CONCEPTION.md, 6.4)

    def basculer_mises_a_jour(self) -> None:
        self.rechargeur.modifier(mises_a_jour=not self.rechargeur.parametres.mises_a_jour)

    def publication_trouvee(self, publication) -> None:
        """Résultat d'une recherche automatique : notification une fois par version."""
        if publication is None:
            return
        self.publication = publication
        if publication.version not in self._notifiees:
            self._notifiees.add(publication.version)
            self.bascule.signaler("maj_disponible", version=publication.version)
        self.rafraichir()

    def rechercher_mises_a_jour(self) -> None:
        """« Rechercher maintenant » : le résultat est toujours notifié."""
        from say4win import __version__

        if self.mises_a_jour is None:
            return

        def rechercher() -> None:
            try:
                publication = self.mises_a_jour.rechercher()
            except Exception as erreur:
                journal.warning("Recherche des mises à jour impossible : %r", erreur)
                self.bascule.signaler("maj_echec", erreur)
                return
            if publication is None:
                self.bascule.signaler("maj_a_jour", version=__version__)
                return
            self._notifiees.discard(publication.version)
            self.publication_trouvee(publication)

        self.en_fond(rechercher)

    def action_de_notification(self, code: str) -> Callable[[], None] | None:
        """Ce que lance un clic sur la notification `code` (None : rien)."""
        return self.installer_mise_a_jour if code == "maj_disponible" else None

    def installer_mise_a_jour(self) -> None:
        """« Installer la version X » : arrêt de la lecture, téléchargement vérifié, puis
        installation (say4win se ferme et l'installateur le relance). Une fenêtre montre la
        progression ; à défaut, une notification annonce le téléchargement."""
        publication, service = self.publication, self.mises_a_jour
        if publication is None or service is None:
            return
        if not service.installee():
            service.ouvrir_page(publication.page)
            return
        with self._verrou_maj:
            if self._annulation_maj is not None:
                return  # déjà en cours : sa fenêtre est ouverte
            self._annulation_maj = annulation = threading.Event()
        self.bascule.arreter()
        self.en_fond(lambda: self._installer(publication, service, annulation))

    def _installer(self, publication, service, annulation: threading.Event) -> None:
        from say4win.mises_a_jour import EmpreinteInvalide, TelechargementAnnule

        fenetre = None

        def echec(code: str, erreur: Exception) -> None:
            self.bascule.signaler(code, erreur)
            if fenetre is not None:
                fenetre.echouer(message(code, erreur))

        ancienne, self._fenetre_maj = self._fenetre_maj, None
        if ancienne is not None:
            ancienne.fermer()  # échec précédent encore affiché
        try:
            if self.creer_fenetre_maj is not None:
                fenetre = self.creer_fenetre_maj(publication.version, annulation.set)
                if not fenetre.demarrer():
                    fenetre = None
            self._fenetre_maj = fenetre
            if fenetre is None:
                self.bascule.signaler("maj_telechargement", version=publication.version)
            chemin = service.telecharger(
                publication,
                progression=fenetre.avancer if fenetre else lambda _recus, _total: None,
                annule=annulation.is_set,
            )
            if fenetre is not None:
                fenetre.installer()
            service.installer(chemin)
        except TelechargementAnnule:
            journal.info("Mise à jour annulée")
            if fenetre is not None:
                fenetre.fermer()
        except EmpreinteInvalide as erreur:
            journal.error("Mise à jour refusée : %s", erreur)
            echec("maj_corrompue", erreur)
        except Exception as erreur:
            journal.error("Mise à jour impossible : %r", erreur)
            echec("maj_impossible", erreur)
        finally:
            self._annulation_maj = None

    def abandonner_mise_a_jour(self) -> None:
        """Fermeture de say4win : arrête le téléchargement et ferme la fenêtre."""
        annulation, fenetre = self._annulation_maj, self._fenetre_maj
        if annulation is not None:
            annulation.set()
        if fenetre is not None:
            fenetre.fermer()


SILENCIEUX = {"parametres_recharges"}
"""Signalements écrits dans la console et le journal, sans notification Windows."""


def executer(
    chemin: Path | None = None,
    raccourci: str | None = None,
    voix_unique: str | None = None,
) -> int:
    """Lance l'application jusqu'à « Quitter » (ou Ctrl+C dans la console). Renvoie le code
    de sortie. `raccourci` et `voix_unique` (ligne de commande) l'emportent sur le fichier.
    """
    # Importés ici : ces modules touchent aux API Win32, au son et à l'icône.
    import ctypes
    import os
    import subprocess

    from say4win import __version__, demarrage, journaux, mises_a_jour, selection
    from say4win.hotkey import Raccourci, RaccourciInvalide
    from say4win.lecture import SortieMiniaudio
    from say4win.panneau import Panneau, rendre_sensible_au_dpi
    from say4win.parametres import Surveillant, dossier
    from say4win.progression import FenetreMiseAJour
    from say4win.synthese import lire
    from say4win.tray import Icone
    from say4win.voix import NOM_CACHE, catalogue

    journaux.configurer()
    rendre_sensible_au_dpi()  # avant la création de toute fenêtre (icône, panneau)
    console = sys.stderr is not None  # None sous pythonw (lancement au démarrage)
    icone: Icone | None = None

    def boite(texte: str, titre: str = "say4win") -> None:
        # MB_ICONINFORMATION | MB_SETFOREGROUND, dans un fil pour ne pas bloquer le menu.
        threading.Thread(
            target=ctypes.windll.user32.MessageBoxW,
            args=(None, texte, titre, 0x40 | 0x10000),
            daemon=True,
        ).start()

    def alerter(texte: str) -> None:
        journal.warning("%s", texte)
        if console:
            print(t("app.message", message=texte), file=sys.stderr, flush=True)
        else:
            ctypes.windll.user32.MessageBoxW(None, texte, "say4win", 0x30)

    def signaler(code: str, erreur: BaseException | None = None, **valeurs: object) -> None:
        texte = message(code, erreur, **valeurs)
        journal.info("Signalement : %s", code)
        if console:
            print(t("app.message", message=texte), file=sys.stderr, flush=True)
        if icone is not None and code not in SILENCIEUX:
            icone.notifier(texte, action=controleur.action_de_notification(code))

    try:
        instance = InstanceUnique()
    except DejaLance:
        alerter(t("app.deja_lance"))
        return 3

    chemin = chemin or chemin_par_defaut()
    boucle_raccourci: Raccourci | None = None
    rechargeur = Rechargeur(
        chemin,
        signaler=signaler,
        changer_raccourci=lambda texte: boucle_raccourci.changer(texte),
        voix_unique=voix_unique,
        raccourci_impose=raccourci is not None,
    )
    texte_raccourci = raccourci or rechargeur.parametres.raccourci

    fond = BoucleDeFond()
    sortie = SortieMiniaudio()

    async def lire_texte(texte: str) -> None:
        reglages = rechargeur.reglages
        # Détection hors de la boucle asyncio : un long texte prend quelques dixièmes de
        # seconde, pendant lesquels un appui d'arrêt doit rester possible.
        segments = await asyncio.to_thread(preparer, texte, reglages.detecteur, reglages.voix)
        await lire(segments, sortie, debit=reglages.debit)

    bascule = Bascule(selection.capturer, lire_texte, fond.soumettre, signaler)
    surveillant = Surveillant(chemin, rechargeur.recharger)
    rechargeur.apres_ecriture = surveillant.connaitre

    def ouvrir_journaux() -> None:
        repertoire = journaux.dossier()
        repertoire.mkdir(parents=True, exist_ok=True)
        os.startfile(repertoire)

    def installer_mise_a_jour(installateur: Path) -> None:
        # L'installateur attend la fin de ce processus (/ATTENDRE) puis relance say4win :
        # le mutex est libéré avant, pour que l'assistant ne refuse pas de s'exécuter.
        nonlocal instance
        journal.info("Mise à jour : lancement de l'installateur, fermeture de say4win")
        instance.liberer()
        try:
            mises_a_jour.lancer_installation(installateur)
        except OSError:
            instance = InstanceUnique()
            raise
        # La fenêtre de progression reste visible pendant que l'installateur se prépare :
        # il n'affiche la sienne qu'après la fin de ce processus.
        time.sleep(mises_a_jour.DELAI_RELAIS)
        boucle_raccourci.arreter()

    controleur = Controleur(
        rechargeur,
        bascule,
        lire_presse_papiers=selection.lire_texte,
        demarrage=demarrage,
        ouvrir_parametres=lambda: subprocess.Popen(["notepad.exe", str(chemin)]),
        ouvrir_journaux=ouvrir_journaux,
        a_propos=lambda: boite(
            t(
                "a_propos.texte",
                version=__version__,
                raccourci=menu.joli_raccourci(boucle_raccourci.texte),
            ),
            t("a_propos.titre"),
        ),
        quitter=lambda: boucle_raccourci.arreter(),
        raccourci=lambda: boucle_raccourci.texte if boucle_raccourci else texte_raccourci,
        raccourci_actif=lambda: boucle_raccourci is not None and boucle_raccourci.actif,
        sortie=sortie,
        mises_a_jour=mises_a_jour.Service(installer=installer_mise_a_jour),
    )
    sortie.sur_son = controleur.son_commence
    controleur.creer_fenetre_maj = FenetreMiseAJour
    panneau = Panneau(
        sur_pause=controleur.basculer_pause,
        sur_arret=controleur.arreter,
        sur_deplacement=controleur.memoriser_position,
        position_memorisee=lambda: rechargeur.parametres.panneau_position,
    )
    if panneau.demarrer():
        controleur.panneau = panneau
    else:
        journal.warning("Panneau de lecture indisponible")
    bascule.sur_etat = controleur.sur_etat
    rechargeur.sur_changement = controleur.rafraichir

    def demarrer_services() -> None:
        surveillant.demarrer()
        futur = fond.soumettre(catalogue(dossier() / NOM_CACHE))
        futur.add_done_callback(
            lambda f: (
                f.cancelled()
                or f.exception() is not None
                or controleur.definir_voix_connues(f.result())
            )
        )
        fond.soumettre(
            mises_a_jour.rechercher_periodiquement(
                controleur.mises_a_jour.rechercher,
                controleur.publication_trouvee,
                actif=lambda: rechargeur.parametres.mises_a_jour,
            )
        )
        controleur.rafraichir()

    def pret() -> None:
        demarrer_services()
        if console:
            print(t("app.pret", raccourci=boucle_raccourci.texte), flush=True)

    def echec(_erreur: OSError) -> None:
        demarrer_services()
        signaler("raccourci_pris", raccourci=texte_raccourci)

    try:
        boucle_raccourci = Raccourci(
            texte_raccourci, bascule.appui, sur_pret=pret, tolerer_echec=True, sur_echec=echec
        )
    except RaccourciInvalide:
        alerter(t("app.raccourci_invalide", raccourci=texte_raccourci))
        fond.fermer()
        instance.liberer()
        return 2

    icone = Icone(menu.construire(controleur.etat(), controleur))

    def afficher(etat: menu.Etat) -> None:
        entrees = menu.construire(etat, controleur)
        icone.mettre_a_jour(entrees, etat.statut, entrees[0].libelle)

    controleur.afficher = afficher
    icone.demarrer()

    def sur_ctrl_c(_evenement: int) -> bool:
        boucle_raccourci.arreter()
        return True

    if console:
        win32api.SetConsoleCtrlHandler(sur_ctrl_c, True)
    try:
        boucle_raccourci.executer()
    finally:
        if console:
            win32api.SetConsoleCtrlHandler(sur_ctrl_c, False)
        surveillant.arreter()
        panneau.detruire()
        icone.arreter()
        fond.fermer()
        controleur.abandonner_mise_a_jour()  # en dernier : visible jusqu'au relais
        instance.liberer()
    return 0
