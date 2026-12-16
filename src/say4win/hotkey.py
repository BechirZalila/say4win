"""Raccourci clavier global : analyse du texte du raccourci et boucle de messages Win32."""

import ctypes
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

    `executer` bloque le fil appelant (boucle de messages) jusqu'à `arreter`.
    """

    IDENTIFIANT = 1

    def __init__(
        self,
        texte: str,
        rappel: Callable[[], None],
        sur_pret: Callable[[], None] = lambda: None,
    ):
        self.modificateurs, self.touche = analyser(texte)
        self.texte = texte
        self.rappel = rappel
        self.sur_pret = sur_pret
        self.pret = threading.Event()
        self._fil: int | None = None

    def executer(self) -> None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32")
        message = wintypes.MSG()
        self._fil = kernel32.GetCurrentThreadId()
        # Crée la file de messages du fil avant que `arreter` puisse y poster WM_QUIT.
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)
        try:
            if not user32.RegisterHotKey(
                None, self.IDENTIFIANT, self.modificateurs | MOD_NOREPEAT, self.touche
            ):
                code = ctypes.get_last_error()
                if code == ERROR_HOTKEY_ALREADY_REGISTERED:
                    raise RaccourciPris(code, f"raccourci déjà utilisé : {self.texte}")
                raise ctypes.WinError(code)
        finally:
            self.pret.set()
        try:
            self.sur_pret()
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == WM_HOTKEY and message.wParam == self.IDENTIFIANT:
                    self.rappel()
        finally:
            user32.UnregisterHotKey(None, self.IDENTIFIANT)

    def arreter(self) -> None:
        if self._fil is not None:
            ctypes.WinDLL("user32").PostThreadMessageW(self._fil, WM_QUIT, 0, 0)
