"""Assemblage de l'application : instance unique, bascule lecture/arrêt, boucle asyncio."""

import asyncio
import concurrent.futures
import logging
import sys
import threading
from collections.abc import Awaitable, Callable

import win32api
import win32event
import winerror

from say4win.langues import LANGUES_PAR_DEFAUT, VOIX_PAR_DEFAUT, Detecteur, segmenter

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
        signaler: Callable[[str, BaseException | None], None] = lambda *_: None,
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


RACCOURCI_PAR_DEFAUT = "alt+esc"


def voix_par_langue(voix_unique: str | None = None) -> dict[str, str]:
    """Voix de chaque langue active ; `voix_unique` impose la même voix partout."""
    if voix_unique is None:
        return dict(VOIX_PAR_DEFAUT)
    return {code: voix_unique for code in LANGUES_PAR_DEFAUT}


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


def executer(raccourci: str = RACCOURCI_PAR_DEFAUT, voix_unique: str | None = None) -> int:
    """Lance l'application jusqu'à Ctrl+C dans la console. Renvoie le code de sortie.

    Version de l'étape 3 : voix par langue (ou `voix_unique`), sans icône ni paramètres.
    """
    # Importés ici : ces modules touchent aux API Win32 et au son dès leur chargement.
    from say4win import selection
    from say4win.hotkey import Raccourci, RaccourciPris
    from say4win.lecture import SortieMiniaudio
    from say4win.synthese import lire

    try:
        instance = InstanceUnique()
    except DejaLance:
        print("say4win est déjà lancé.", file=sys.stderr)
        return 3

    fond = BoucleDeFond()
    sortie = SortieMiniaudio()
    detecteur = Detecteur(LANGUES_PAR_DEFAUT)
    voix = voix_par_langue(voix_unique)

    async def lire_texte(texte: str) -> None:
        # Détection hors de la boucle asyncio : un long texte prend quelques dixièmes de
        # seconde, pendant lesquels un appui d'arrêt doit rester possible.
        segments = await asyncio.to_thread(preparer, texte, detecteur, voix)
        await lire(segments, sortie)

    def signaler(code: str, erreur: BaseException | None) -> None:
        messages = {
            "selection_vide": "Aucun texte sélectionné.",
            "echec_lecture": f"Lecture impossible : {erreur}",
            "presse_papiers_indisponible": "Presse-papiers occupé par une autre application.",
        }
        print(f"say4win : {messages.get(code, code)}", file=sys.stderr)

    bascule = Bascule(selection.capturer, lire_texte, fond.soumettre, signaler)

    def pret() -> None:
        print(
            f"say4win prêt : {raccourci} lit la sélection, Ctrl+C dans cette console pour quitter.",
            flush=True,
        )

    boucle_raccourci = Raccourci(raccourci, bascule.appui, sur_pret=pret)

    def sur_ctrl_c(_evenement: int) -> bool:
        boucle_raccourci.arreter()
        return True

    win32api.SetConsoleCtrlHandler(sur_ctrl_c, True)
    try:
        boucle_raccourci.executer()
    except RaccourciPris:
        print(f"say4win : le raccourci {raccourci} est déjà utilisé.", file=sys.stderr)
        return 2
    finally:
        win32api.SetConsoleCtrlHandler(sur_ctrl_c, False)
        fond.fermer()
        instance.liberer()
    return 0
