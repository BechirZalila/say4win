"""Assemblage de l'application : instance unique, bascule lecture/arrêt, boucle asyncio."""

import asyncio
import concurrent.futures
import logging
import sys
import threading
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

import win32api
import win32event
import winerror

from say4win.i18n import choisir_langue, definir_langue, t
from say4win.langues import Detecteur, segmenter
from say4win.parametres import Chargement, Parametres, charger, chemin_par_defaut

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
    """Un appui lit la sélection ; un appui pendant la lecture l'arrête."""

    def __init__(
        self,
        capturer: Callable[[], str | None],
        lire_texte: Callable[[str], Awaitable[None]],
        soumettre: Callable[[Awaitable[None]], concurrent.futures.Future],
        signaler: Callable[..., None] = lambda *_, **__: None,
    ):
        self.capturer = capturer
        self.lire_texte = lire_texte
        self.soumettre = soumettre
        self.signaler = signaler
        self._lecture: concurrent.futures.Future | None = None

    @property
    def en_lecture(self) -> bool:
        return self._lecture is not None and not self._lecture.done()

    def appui(self) -> str:
        """Renvoie ce qui a été fait : `arret`, `vide`, `erreur` ou `lecture`."""
        if self.en_lecture:
            self._lecture.cancel()
            journal.info("Lecture arrêtée")
            return "arret"
        try:
            texte = self.capturer()
        except Exception as erreur:
            # Presse-papiers tenu par une autre application, en général : l'appui est
            # perdu, mais l'application doit continuer à écouter le raccourci.
            journal.warning("Capture impossible : %r", erreur)
            self.signaler("presse_papiers_indisponible", erreur)
            return "erreur"
        if not texte or not texte.strip():
            self.signaler("selection_vide", None)
            return "vide"
        self._lecture = self.soumettre(self.lire_texte(texte))
        self._lecture.add_done_callback(self._fin)
        return "lecture"

    def _fin(self, lecture: concurrent.futures.Future) -> None:
        if lecture.cancelled():
            return
        erreur = lecture.exception()
        if erreur is not None:
            journal.error("Échec de la lecture : %r", erreur)
            self.signaler("echec_lecture", erreur)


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

    def recharger(self) -> None:
        journal.info("Paramètres modifiés, rechargement")
        self._appliquer(charger(self.chemin), premier=False)
        self.signaler("parametres_recharges")


def executer(
    chemin: Path | None = None,
    raccourci: str | None = None,
    voix_unique: str | None = None,
) -> int:
    """Lance l'application jusqu'à Ctrl+C dans la console. Renvoie le code de sortie.

    Version de l'étape 4 : paramètres rechargés à chaud, sans icône. `raccourci` et
    `voix_unique` (options de la ligne de commande) l'emportent sur le fichier.
    """
    # Importés ici : ces modules touchent aux API Win32 et au son dès leur chargement.
    from say4win import selection
    from say4win.hotkey import Raccourci, RaccourciInvalide, RaccourciPris
    from say4win.lecture import SortieMiniaudio
    from say4win.parametres import Surveillant, dossier
    from say4win.synthese import lire
    from say4win.voix import NOM_CACHE, catalogue

    def afficher(texte: str) -> None:
        print(t("app.message", message=texte), file=sys.stderr, flush=True)

    def signaler(code: str, erreur: BaseException | None = None, **valeurs: object) -> None:
        afficher(message(code, erreur, **valeurs))

    try:
        instance = InstanceUnique()
    except DejaLance:
        afficher(t("app.deja_lance"))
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

    def pret() -> None:
        surveillant.demarrer()
        # Rafraîchit le cache de la liste des voix (utilisé par le menu de l'étape 5). Elle
        # ne sert pas à refuser une voix : fr-FR-DeniseNeural fonctionne mais n'y figure plus.
        fond.soumettre(catalogue(dossier() / NOM_CACHE))
        print(t("app.pret", raccourci=boucle_raccourci.texte), flush=True)

    try:
        boucle_raccourci = Raccourci(texte_raccourci, bascule.appui, sur_pret=pret)
    except RaccourciInvalide:
        afficher(t("app.raccourci_invalide", raccourci=texte_raccourci))
        fond.fermer()
        instance.liberer()
        return 2

    def sur_ctrl_c(_evenement: int) -> bool:
        boucle_raccourci.arreter()
        return True

    win32api.SetConsoleCtrlHandler(sur_ctrl_c, True)
    try:
        boucle_raccourci.executer()
    except RaccourciPris:
        afficher(t("app.raccourci_pris", raccourci=texte_raccourci))
        return 2
    finally:
        win32api.SetConsoleCtrlHandler(sur_ctrl_c, False)
        surveillant.arreter()
        fond.fermer()
        instance.liberer()
    return 0
