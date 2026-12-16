"""Panneau de lecture (CONCEPTION.md, 4.6 bis) : petite fenêtre au-dessus des autres, qui
ne prend jamais le focus, avec une animation et les boutons Pause/Reprendre et Arrêter.

La fenêtre `tkinter` vit dans son propre fil ; les autres fils la pilotent par une file
de commandes. Elle est affichée une fois hors de l'écran au démarrage, puis montrée et
cachée par l'API Windows sans activation (`SWP_NOACTIVATE`), car un simple `deiconify`
prendrait le focus à la fenêtre où l'utilisateur travaille.
"""

import concurrent.futures
import ctypes
import logging
import math
import queue
import threading
import time
from collections.abc import Callable
from ctypes import wintypes

journal = logging.getLogger(__name__)

LARGEUR, HAUTEUR = 168, 48
MARGE_BAS = 56
PERIODE_MS = 40
FOND = "#202124"
SURVOL = "#3c4043"
BLANC = "#f1f3f4"
ACCENT = "#8ab4f8"

Rectangle = tuple[int, int, int, int]  # gauche, haut, droite, bas


def position_initiale(
    taille: tuple[int, int],
    zone_travail: Rectangle,
    ecran_virtuel: Rectangle,
    memorisee: tuple[int, int] | None,
) -> tuple[int, int]:
    """Position mémorisée si le panneau y reste visible, sinon en bas au centre de la zone
    de travail de l'écran principal (au-dessus de la barre des tâches)."""
    largeur, hauteur = taille
    if memorisee is not None:
        x, y = memorisee
        g, h, d, b = ecran_virtuel
        if g <= x and h <= y and x + largeur <= d and y + hauteur <= b:
            return x, y
    g, h, d, b = zone_travail
    return g + (d - g - largeur) // 2, b - hauteur - MARGE_BAS


def zone_travail() -> Rectangle:
    rect = wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)
    return rect.left, rect.top, rect.right, rect.bottom


def ecran_virtuel() -> Rectangle:
    m = ctypes.windll.user32.GetSystemMetrics
    x, y = m(76), m(77)  # SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN
    return x, y, x + m(78), y + m(79)


def rendre_sensible_au_dpi() -> None:
    """À appeler avant toute création de fenêtre : texte et dessins nets en haute densité."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # par moniteur
    except (AttributeError, OSError):
        pass


_user32 = ctypes.WinDLL("user32", use_last_error=True) if hasattr(ctypes, "WinDLL") else None
if _user32 is not None:
    _user32.GetParent.restype = wintypes.HWND
    _user32.GetParent.argtypes = [wintypes.HWND]
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    _user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    _user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    _user32.SetWindowPos.argtypes = (
        [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [ctypes.c_uint]
    )
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]

GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
HWND_TOPMOST = wintypes.HWND(-1)
SWP_NOSIZE, SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x0001, 0x0010, 0x0040
SW_HIDE = 0


class Panneau:
    """Panneau piloté depuis n'importe quel fil.

    `montrer` (attente du premier son), `jouer` (son en cours), `pause(True/False)`,
    `fermer(delai)`. Les rappels sont appelés dans le fil du panneau.
    """

    def __init__(
        self,
        *,
        sur_pause: Callable[[], None],
        sur_arret: Callable[[], None],
        sur_deplacement: Callable[[int, int], None] = lambda _x, _y: None,
        position_memorisee: Callable[[], tuple[int, int] | None] = lambda: None,
    ):
        self.sur_pause = sur_pause
        self.sur_arret = sur_arret
        self.sur_deplacement = sur_deplacement
        self.position_memorisee = position_memorisee
        self._commandes: queue.SimpleQueue = queue.SimpleQueue()
        self._pret = threading.Event()
        self._fil = threading.Thread(target=self._executer, name="panneau", daemon=True)
        self._etat = {"visible": False, "mode": "cache", "position": None}
        self._generation = 0

    # Interface pour les autres fils

    def demarrer(self, delai: float = 5.0) -> bool:
        self._fil.start()
        return self._pret.wait(delai)

    def montrer(self) -> None:
        self._commandes.put(("montrer",))

    def jouer(self) -> None:
        self._commandes.put(("jouer",))

    def pause(self, active: bool) -> None:
        self._commandes.put(("pause", active))

    def fermer(self, delai: float = 0.0) -> None:
        self._commandes.put(("fermer", delai))

    def detruire(self) -> None:
        self._commandes.put(("detruire",))
        self._fil.join(5)

    def appeler(self, fonction: Callable[[], object]) -> concurrent.futures.Future:
        """Exécute `fonction` dans le fil du panneau (tests, diagnostics)."""
        futur: concurrent.futures.Future = concurrent.futures.Future()
        self._commandes.put(("appeler", fonction, futur))
        return futur

    def etat(self) -> dict:
        return dict(self._etat)

    # Fil du panneau

    def _executer(self) -> None:
        import tkinter as tk

        try:
            premier_plan = _user32.GetForegroundWindow()
            self._tk = racine = tk.Tk()
            racine.withdraw()
            racine.overrideredirect(True)
            racine.attributes("-topmost", True)
            racine.configure(bg=FOND)
            self._echelle = racine.winfo_fpixels("1i") / 96
            self._largeur = round(LARGEUR * self._echelle)
            self._hauteur = round(HAUTEUR * self._echelle)
            self._canevas = tk.Canvas(
                racine,
                width=self._largeur,
                height=self._hauteur,
                bg=FOND,
                highlightthickness=0,
                cursor="fleur",
            )
            self._canevas.pack()
            # Une fois affichée hors de l'écran, la fenêtre reste « affichée » pour Tk ;
            # elle est ensuite montrée et cachée par l'API Windows, sans activation.
            racine.geometry(f"{self._largeur}x{self._hauteur}+-32000+-32000")
            racine.deiconify()
            racine.update()
            self._hwnd = _user32.GetParent(racine.winfo_id())
            style = _user32.GetWindowLongPtrW(self._hwnd, GWL_EXSTYLE)
            _user32.SetWindowLongPtrW(
                self._hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
            )
            _user32.ShowWindow(self._hwnd, SW_HIDE)
            self._arrondir()
            if premier_plan:
                _user32.SetForegroundWindow(premier_plan)
            self._mode = "cache"
            self._survol = None
            self._glisse = None
            self._t0 = time.monotonic()
            self._lier()
            racine.after(PERIODE_MS, self._tic)
        except Exception:
            journal.exception("Création du panneau impossible")
            self._pret.set()
            return
        self._pret.set()
        try:
            racine.mainloop()
        finally:
            self._etat.update(visible=False, mode="cache")
            # Tk doit être libéré dans le fil qui l'a créé (sinon « Tcl_AsyncDelete :
            # async handler deleted by the wrong thread » et arrêt brutal du processus).
            self._canevas = self._tk = racine = None
            import gc

            gc.collect()

    def _arrondir(self) -> None:
        # Coins arrondis de Windows 11 (sans effet ailleurs).
        try:
            preference = ctypes.c_int(2)  # DWMWCP_ROUND
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                self._hwnd, 33, ctypes.byref(preference), ctypes.sizeof(preference)
            )
        except (AttributeError, OSError):
            pass

    def _lier(self) -> None:
        c = self._canevas
        c.bind("<ButtonPress-1>", self._appui)
        c.bind("<B1-Motion>", self._glisser)
        c.bind("<ButtonRelease-1>", self._relache)
        c.bind("<Motion>", lambda e: self._survoler(self._bouton_sous(e.x, e.y)))
        c.bind("<Leave>", lambda _e: self._survoler(None))

    # Géométrie des boutons (coordonnées du canevas)

    def _boutons(self) -> dict[str, tuple[float, float, float, float]]:
        s, h = self._echelle, self._hauteur
        cote = 32 * s
        y0 = (h - cote) / 2
        x_arret = self._largeur - 8 * s - cote
        x_pause = x_arret - 4 * s - cote
        return {
            "pause": (x_pause, y0, x_pause + cote, y0 + cote),
            "arret": (x_arret, y0, x_arret + cote, y0 + cote),
        }

    def _bouton_sous(self, x: float, y: float) -> str | None:
        for nom, (g, h, d, b) in self._boutons().items():
            if g <= x <= d and h <= y <= b:
                return nom
        return None

    def _survoler(self, nom: str | None) -> None:
        if nom != self._survol:
            self._survol = nom
            self._canevas.configure(cursor="hand2" if nom else "fleur")
            self._dessiner()

    # Souris : boutons et déplacement

    def _appui(self, evenement) -> None:
        bouton = self._bouton_sous(evenement.x, evenement.y)
        if bouton is not None:
            self._glisse = None
            rappel = self.sur_pause if bouton == "pause" else self.sur_arret
            try:
                rappel()
            except Exception:
                journal.exception("Échec du bouton %s du panneau", bouton)
            return
        self._glisse = (
            evenement.x_root - self._tk.winfo_x(),
            evenement.y_root - self._tk.winfo_y(),
            False,
        )

    def _glisser(self, evenement) -> None:
        if self._glisse is None:
            return
        dx, dy, _ = self._glisse
        x, y = evenement.x_root - dx, evenement.y_root - dy
        self._placer(x, y)
        self._glisse = (dx, dy, True)

    def _relache(self, _evenement) -> None:
        if self._glisse is not None and self._glisse[2]:
            x, y = self._etat["position"]
            try:
                self.sur_deplacement(x, y)
            except Exception:
                journal.exception("Mémorisation de la position du panneau impossible")
        self._glisse = None

    def _placer(self, x: int, y: int, montrer: bool = False) -> None:
        drapeaux = SWP_NOSIZE | SWP_NOACTIVATE | (SWP_SHOWWINDOW if montrer else 0)
        _user32.SetWindowPos(self._hwnd, HWND_TOPMOST, x, y, 0, 0, drapeaux)
        self._tk.geometry(f"+{x}+{y}")
        self._etat["position"] = (x, y)

    # Commandes

    def _tic(self) -> None:
        try:
            while True:
                try:
                    commande = self._commandes.get_nowait()
                except queue.Empty:
                    break
                if commande[0] == "detruire":
                    self._tk.destroy()
                    return
                self._traiter(commande)
            if self._mode != "cache":
                self._dessiner()
        except Exception:
            journal.exception("Erreur du panneau")
        self._tk.after(PERIODE_MS, self._tic)

    def _traiter(self, commande: tuple) -> None:
        nom = commande[0]
        if nom == "montrer":
            self._generation += 1
            if self._mode == "cache":
                taille = (self._largeur, self._hauteur)
                x, y = position_initiale(
                    taille, zone_travail(), ecran_virtuel(), self.position_memorisee()
                )
                self._placer(x, y, montrer=True)
            self._changer_mode("attente")
        elif nom == "jouer":
            if self._mode == "attente":
                self._changer_mode("lecture")
        elif nom == "pause":
            if self._mode in ("attente", "lecture", "pause"):
                self._changer_mode("pause" if commande[1] else "lecture")
        elif nom == "fermer":
            generation = self._generation
            delai_ms = max(0, round(commande[1] * 1000))
            self._tk.after(delai_ms, lambda: self._cacher_si(generation))
        elif nom == "appeler":
            _, fonction, futur = commande
            try:
                futur.set_result(fonction())
            except Exception as erreur:
                futur.set_exception(erreur)

    def _cacher_si(self, generation: int) -> None:
        # Une nouvelle lecture montrée entre-temps annule la fermeture prévue.
        if generation == self._generation and self._mode != "cache":
            _user32.ShowWindow(self._hwnd, SW_HIDE)
            self._changer_mode("cache")

    def _changer_mode(self, mode: str) -> None:
        self._mode = mode
        self._etat.update(mode=mode, visible=mode != "cache")
        if mode != "cache":
            self._dessiner()

    # Dessin

    def _dessiner(self) -> None:
        c, s = self._canevas, self._echelle
        c.delete("all")
        t = time.monotonic() - self._t0
        milieu = self._hauteur / 2
        x0 = 18 * s
        if self._mode == "attente":
            for i in range(3):
                phase = (math.sin(t * 6 - i * 0.9) + 1) / 2
                r = (3 + 2.5 * phase) * s
                cx = x0 + i * 16 * s
                c.create_oval(cx - r, milieu - r, cx + r, milieu + r, fill=ACCENT, width=0)
        else:
            for i in range(5):
                if self._mode == "lecture":
                    hauteur = (6 + 12 * abs(math.sin(t * 7 + i * 1.3))) * s
                else:
                    hauteur = 4 * s
                cx = x0 - 6 * s + i * 9 * s
                c.create_rectangle(
                    cx, milieu - hauteur, cx + 5 * s, milieu + hauteur, fill=ACCENT, width=0
                )
        for nom, (g, h, d, b) in self._boutons().items():
            if nom == self._survol:
                c.create_oval(g, h, d, b, fill=SURVOL, width=0)
            cx, cy, u = (g + d) / 2, (h + b) / 2, 6 * s
            if nom == "arret":
                c.create_rectangle(cx - u, cy - u, cx + u, cy + u, fill=BLANC, width=0)
            elif self._mode == "pause":
                c.create_polygon(
                    cx - u * 0.8, cy - u, cx - u * 0.8, cy + u, cx + u, cy, fill=BLANC, width=0
                )
            else:
                c.create_rectangle(cx - u, cy - u, cx - u * 0.25, cy + u, fill=BLANC, width=0)
                c.create_rectangle(cx + u * 0.25, cy - u, cx + u, cy + u, fill=BLANC, width=0)
