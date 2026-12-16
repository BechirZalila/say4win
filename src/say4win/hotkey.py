"""Raccourci clavier global : analyse du texte du raccourci et boucle de messages Win32."""

import concurrent.futures
import ctypes
import queue
import threading
from collections.abc import Callable
from ctypes import wintypes

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
WM_APP = 0x8000
ERROR_HOTKEY_ALREADY_REGISTERED = 1409

MODIFICATEURS = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
}

TOUCHES = {
    "space": 0x20,
    "enter": 0x0D,
    "tab": 0x09,
    "esc": 0x1B,
    "escape": 0x1B,
    "backspace": 0x08,
    "insert": 0x2D,
    "delete": 0x2E,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "pause": 0x13,
}
TOUCHES |= {chr(c): c for c in range(ord("a"), ord("z") + 1)} | {
    chr(c).lower(): c for c in range(ord("A"), ord("Z") + 1)
}
TOUCHES |= {str(n): 0x30 + n for n in range(10)}
TOUCHES |= {f"f{n}": 0x6F + n for n in range(1, 25)}


class RaccourciInvalide(ValueError):
    """Le texte ne décrit pas un raccourci utilisable."""


class RaccourciPris(OSError):
    """Le raccourci est déjà enregistré par une autre application."""


VK_MENU, VK_LWIN, VK_RWIN = 0x12, 0x5B, 0x5C
# Touche virtuelle non attribuée, celle qu'utilise AutoHotkey (#MenuMaskKey).
VK_MASQUE = 0xE8
KEYEVENTF_KEYUP = 0x0002


def _tenue(code: int) -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(code) & 0x8000)


def _envoyer(code: int, relacher: bool) -> None:
    ctypes.windll.user32.keybd_event(code, 0, KEYEVENTF_KEYUP if relacher else 0, 0)


def masquer_modificateurs(
    tenue: Callable[[int], bool] = _tenue,
    envoyer: Callable[[int, bool], None] = _envoyer,
) -> None:
    """Envoie une touche neutre si Alt ou Windows est encore tenu.

    Le raccourci avale sa touche principale (Échap) : l'application au premier plan ne
    voit qu'Alt enfoncé puis relâché, active sa barre de menu, et le Ctrl+C simulé s'y
    perd. Windows ouvrirait de même le menu Démarrer. Une touche neutre entre l'appui et
    le relâchement l'en empêche.
    """
    if any(tenue(code) for code in (VK_MENU, VK_LWIN, VK_RWIN)):
        envoyer(VK_MASQUE, False)
        envoyer(VK_MASQUE, True)


def analyser(texte: str) -> tuple[int, int]:
    """`"ctrl+alt+space"` → (modificateurs Win32, code de touche virtuelle)."""
    parties = [partie.strip().lower() for partie in texte.split("+")]
    if not texte.strip() or any(not partie for partie in parties):
        raise RaccourciInvalide(f"raccourci vide ou mal formé : {texte!r}")
    *noms_modificateurs, nom_touche = parties
    modificateurs = 0
    for nom in noms_modificateurs:
        if nom not in MODIFICATEURS:
            raise RaccourciInvalide(f"modificateur inconnu : {nom!r}")
        if modificateurs & MODIFICATEURS[nom]:
            raise RaccourciInvalide(f"modificateur répété : {nom!r}")
        modificateurs |= MODIFICATEURS[nom]
    if nom_touche not in TOUCHES:
        raise RaccourciInvalide(f"touche inconnue : {nom_touche!r}")
    if not modificateurs:
        raise RaccourciInvalide("un raccourci global demande au moins un modificateur")
    return modificateurs, TOUCHES[nom_touche]


class Raccourci:
    """Enregistre un raccourci global et appelle `rappel` à chaque appui.

    `executer` bloque le fil appelant (boucle de messages) jusqu'à `arreter`. `changer`
    remplace le raccourci pendant que la boucle tourne. Avec `tolerer_echec`, un raccourci
    déjà pris au démarrage n'arrête pas la boucle : `sur_echec` est appelé et `changer`
    pourra en enregistrer un autre.
    """

    def __init__(
        self,
        texte: str,
        rappel: Callable[[], None],
        sur_pret: Callable[[], None] = lambda: None,
        *,
        tolerer_echec: bool = False,
        sur_echec: Callable[[OSError], None] = lambda _erreur: None,
        masquer: Callable[[], None] = masquer_modificateurs,
    ):
        self.modificateurs, self.touche = analyser(texte)
        self.texte = texte
        self.rappel = rappel
        self.sur_pret = sur_pret
        self.tolerer_echec = tolerer_echec
        self.sur_echec = sur_echec
        self.masquer = masquer
        self.pret = threading.Event()
        self._fil: int | None = None
        self._identifiant: int | None = None
        """Identifiant Win32 du raccourci enregistré, None s'il n'y en a aucun."""
        self._demandes: queue.SimpleQueue = queue.SimpleQueue()

    def executer(self) -> None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32")
        message = wintypes.MSG()
        self._fil = kernel32.GetCurrentThreadId()
        # Crée la file de messages du fil avant que `arreter` puisse y poster WM_QUIT.
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)
        erreur_initiale = None
        try:
            self._enregistrer(user32, 1, self.texte, self.modificateurs, self.touche)
            self._identifiant = 1
        except OSError as erreur:
            if not self.tolerer_echec:
                raise
            erreur_initiale = erreur
        finally:
            self.pret.set()
        try:
            if erreur_initiale is None:
                self.sur_pret()
            else:
                self.sur_echec(erreur_initiale)
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == WM_HOTKEY and message.wParam == self._identifiant:
                    # Tout de suite, avant que l'utilisateur ne relâche Alt.
                    self.masquer()
                    self.rappel()
                elif message.message == WM_APP:
                    self._traiter_demandes(user32)
        finally:
            if self._identifiant is not None:
                user32.UnregisterHotKey(None, self._identifiant)
                self._identifiant = None
            self._fil = None
            self._traiter_demandes(None)

    @staticmethod
    def _enregistrer(user32, identifiant: int, texte: str, modificateurs: int, touche: int):
        if not user32.RegisterHotKey(None, identifiant, modificateurs | MOD_NOREPEAT, touche):
            code = ctypes.get_last_error()
            if code == ERROR_HOTKEY_ALREADY_REGISTERED:
                raise RaccourciPris(code, f"raccourci déjà utilisé : {texte}")
            raise ctypes.WinError(code)

    def _traiter_demandes(self, user32) -> None:
        """Dans le fil de la boucle : applique les changements demandés par `changer`."""
        while True:
            try:
                texte, modificateurs, touche, futur = self._demandes.get_nowait()
            except queue.Empty:
                return
            if user32 is None:
                futur.set_exception(RuntimeError("boucle du raccourci arrêtée"))
                continue
            actif = self._identifiant is not None
            if actif and (modificateurs, touche) == (self.modificateurs, self.touche):
                self.texte = texte
                futur.set_result(texte)
                continue
            # Le nouveau raccourci est enregistré avant de libérer l'ancien : s'il est pris,
            # l'ancien reste actif.
            nouvel_identifiant = 2 if self._identifiant == 1 else 1
            try:
                self._enregistrer(user32, nouvel_identifiant, texte, modificateurs, touche)
            except OSError as erreur:
                futur.set_exception(erreur)
                continue
            if actif:
                user32.UnregisterHotKey(None, self._identifiant)
            self._identifiant = nouvel_identifiant
            self.texte, self.modificateurs, self.touche = texte, modificateurs, touche
            futur.set_result(texte)

    def changer(self, texte: str) -> concurrent.futures.Future:
        """Demande le remplacement du raccourci ; le futur échoue avec `RaccourciPris`
        si le nouveau est déjà pris (l'ancien reste alors actif).

        `RaccourciInvalide` est levée tout de suite si le texte est mal formé.
        """
        modificateurs, touche = analyser(texte)
        futur: concurrent.futures.Future = concurrent.futures.Future()
        fil = self._fil
        if fil is None:
            futur.set_exception(RuntimeError("boucle du raccourci arrêtée"))
            return futur
        self._demandes.put((texte, modificateurs, touche, futur))
        ctypes.WinDLL("user32").PostThreadMessageW(fil, WM_APP, 0, 0)
        return futur

    @property
    def actif(self) -> bool:
        """Vrai si un raccourci est enregistré."""
        return self._identifiant is not None

    def arreter(self) -> None:
        if self._fil is not None:
            ctypes.WinDLL("user32").PostThreadMessageW(self._fil, WM_QUIT, 0, 0)
