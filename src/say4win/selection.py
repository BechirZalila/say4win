"""Capture du texte sélectionné par une copie simulée, sans perdre le presse-papiers."""

import ctypes
import logging
import time
from collections.abc import Callable
from contextlib import contextmanager

import pywintypes
import win32clipboard

journal = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GlobalSize.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
user32.GetForegroundWindow.restype = ctypes.c_void_p
user32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]

VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN = 0x10, 0x11, 0x12, 0x5B, 0x5C
VK_C = 0x43
KEYEVENTF_KEYUP = 0x0002
MODIFICATEURS = (VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN)

# Fenêtres où Ctrl+C interrompt le programme : la copie y passe par Ctrl+Maj+C.
CLASSES_TERMINAL = {
    "ConsoleWindowClass",  # console Windows classique
    "CASCADIA_HOSTING_WINDOW_CLASS",  # Windows Terminal
    "mintty",  # Git Bash, Cygwin, MSYS2
}

# Formats qui ne sont pas des blocs de mémoire globale (objets GDI, affichage par le
# propriétaire) : on ne sait pas les copier, Windows les recrée en partie lui-même.
FORMATS_IGNORES = {2, 3, 9, 14, 0x80, 0x82, 0x83, 0x8E}

DELAI_COPIE = 0.8
"""Attente du début de la copie (premier changement du presse-papiers)."""
DELAI_TEXTE = 2.0
"""Attente du texte après le début de la copie : Acrobat Reader l'écrit jusqu'à 1,3 s plus
tard (journal de bord #30)."""
CALME = 0.1
"""Le presse-papiers doit rester inchangé ce temps avant la restauration, pour que
l'application ait fini d'écrire ses formats."""
DELAI_RELACHEMENT = 1.0

Sauvegarde = list[tuple[int, bytes]]


def est_terminal(classe: str) -> bool:
    return classe in CLASSES_TERMINAL


def classe_premier_plan() -> str:
    tampon = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(user32.GetForegroundWindow(), tampon, len(tampon))
    return tampon.value


def numero_sequence() -> int:
    return user32.GetClipboardSequenceNumber()


@contextmanager
def ouvert(essais: int = 20):
    """Ouvre le presse-papiers, en réessayant s'il est tenu par une autre application."""
    for essai in range(essais):
        try:
            win32clipboard.OpenClipboard()
            break
        except pywintypes.error:
            if essai == essais - 1:
                raise
            time.sleep(0.02)
    try:
        yield
    finally:
        win32clipboard.CloseClipboard()


def _octets(format_: int) -> bytes | None:
    try:
        poignee = win32clipboard.GetClipboardDataHandle(format_)
    except pywintypes.error:
        return None
    taille = kernel32.GlobalSize(poignee)
    if not poignee or not taille:
        return None
    pointeur = kernel32.GlobalLock(poignee)
    if not pointeur:
        return None
    try:
        return ctypes.string_at(pointeur, taille)
    finally:
        kernel32.GlobalUnlock(poignee)


def sauvegarder() -> Sauvegarde:
    """Copie brute de chaque format du presse-papiers qui tient en mémoire globale."""
    contenu = []
    with ouvert():
        format_ = 0
        while format_ := win32clipboard.EnumClipboardFormats(format_):
            if format_ in FORMATS_IGNORES:
                continue
            octets = _octets(format_)
            if octets is not None:
                contenu.append((format_, octets))
    return contenu


def restaurer(sauvegarde: Sauvegarde) -> None:
    """Remet le contenu sauvegardé, marqué pour ne pas entrer dans l'historique (Win+V)."""
    exclusion = win32clipboard.RegisterClipboardFormat(
        "ExcludeClipboardContentFromMonitorProcessing"
    )
    with ouvert():
        win32clipboard.EmptyClipboard()
        for format_, octets in sauvegarde:
            try:
                win32clipboard.SetClipboardData(format_, octets)
            except pywintypes.error as erreur:
                journal.warning("Format %d non restauré : %s", format_, erreur)
        if sauvegarde:
            win32clipboard.SetClipboardData(exclusion, b"\0")


def lire_texte() -> str | None:
    with ouvert():
        if not win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
            return None
        return win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)


def _texte_disponible() -> str | None:
    """Texte du presse-papiers, ou None s'il manque ou si le presse-papiers est occupé
    (l'application est encore en train d'écrire)."""
    try:
        return lire_texte()
    except pywintypes.error:
        return None


def _attendre_le_calme(delai: float) -> None:
    """Attend que le numéro de séquence reste stable `CALME` secondes (au plus `delai`)."""
    fin = time.monotonic() + delai
    numero, depuis = numero_sequence(), time.monotonic()
    while time.monotonic() < fin and time.monotonic() - depuis < CALME:
        time.sleep(0.01)
        if numero_sequence() != numero:
            numero, depuis = numero_sequence(), time.monotonic()


def _touche(code: int, relacher: bool = False) -> None:
    user32.keybd_event(code, 0, KEYEVENTF_KEYUP if relacher else 0, 0)


def attendre_relachement(delai: float = DELAI_RELACHEMENT) -> None:
    """Attend que les touches de modification du raccourci soient relâchées.

    Sinon Ctrl+C partirait en Ctrl+Alt+C. Passé le délai, on les relâche nous-mêmes.
    """
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        if not any(user32.GetAsyncKeyState(code) & 0x8000 for code in MODIFICATEURS):
            return
        time.sleep(0.01)
    for code in MODIFICATEURS:
        if user32.GetAsyncKeyState(code) & 0x8000:
            _touche(code, relacher=True)


def envoyer_copie(terminal: bool) -> None:
    """Simule Ctrl+C, ou Ctrl+Maj+C dans un terminal."""
    _touche(VK_CONTROL)
    if terminal:
        _touche(VK_SHIFT)
    _touche(VK_C)
    _touche(VK_C, relacher=True)
    if terminal:
        _touche(VK_SHIFT, relacher=True)
    _touche(VK_CONTROL, relacher=True)


def capturer(
    *,
    copier: Callable[[bool], None] = envoyer_copie,
    relacher: Callable[[], None] = attendre_relachement,
    classe: Callable[[], str] = classe_premier_plan,
    delai: float = DELAI_COPIE,
    delai_texte: float = DELAI_TEXTE,
) -> str | None:
    """Renvoie le texte sélectionné dans la fenêtre au premier plan, ou None.

    Le presse-papiers retrouve son contenu d'avant dès que la copie a été lue.
    """
    relacher()
    sauvegarde = sauvegarder()
    avant = numero_sequence()
    fenetre = classe()  # nom technique de la classe, journalisé (jamais le titre)
    copier(est_terminal(fenetre))
    fin = time.monotonic() + delai
    while numero_sequence() == avant:
        if time.monotonic() > fin:
            journal.info("Aucune copie reçue : pas de sélection (fenêtre %s)", fenetre)
            return None
        time.sleep(0.01)
    try:
        # Le texte peut arriver bien après le début de la copie (Acrobat Reader).
        fin = time.monotonic() + delai_texte
        while not (texte := _texte_disponible()) and time.monotonic() < fin:
            time.sleep(0.02)
        if texte:
            # D'autres formats peuvent suivre : laisser l'application finir, puis relire.
            _attendre_le_calme(delai_texte)
            texte = _texte_disponible() or texte
    finally:
        restaurer(sauvegarde)
    journal.info("Sélection capturée : %d caractères (fenêtre %s)", len(texte or ""), fenetre)
    return texte
