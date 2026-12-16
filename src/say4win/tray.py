"""Icône de la zone de notification : traduction du modèle `menu` vers pystray.

Les notifications passent par l'icône (`Icon.notify`, bulles affichées comme des
notifications Windows), sans dépendance supplémentaire.
"""

import logging
import threading
from collections.abc import Callable, Sequence

import pystray
from PIL import Image, ImageDraw

from say4win.menu import SEPARATEUR, Entree

journal = logging.getLogger(__name__)

COULEURS = {"pret": (47, 111, 222), "lecture": (46, 158, 91), "erreur": (192, 57, 43)}
TAILLE = 64


def image(statut: str = "pret") -> Image.Image:
    """Haut-parleur blanc et ondes sur un carré arrondi coloré selon l'état."""
    fond = COULEURS.get(statut, COULEURS["pret"])
    img = Image.new("RGBA", (TAILLE, TAILLE), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, TAILLE - 3, TAILLE - 3), radius=14, fill=fond)
    blanc = (255, 255, 255)
    d.rectangle((12, 25, 21, 39), fill=blanc)
    d.polygon([(21, 25), (33, 14), (33, 50), (21, 39)], fill=blanc)
    for rayon in (9, 17):
        boite = (33 - rayon, 32 - rayon, 33 + rayon, 32 + rayon)
        d.arc(boite, start=-45, end=45, fill=blanc, width=4)
    return img


def _appel(action: Callable[[], None]) -> Callable[[object, object], None]:
    # pystray choisit les arguments selon co_argcount : deux arguments exactement.
    def appel(_icone, _entree):
        try:
            action()
        except Exception:
            journal.exception("Échec d'une action du menu")

    return appel


def vers_pystray(entrees: Sequence[Entree]) -> pystray.Menu:
    elements = []
    for e in entrees:
        if e is SEPARATEUR:
            elements.append(pystray.Menu.SEPARATOR)
        elif e.sous_menu:
            elements.append(pystray.MenuItem(e.libelle, vers_pystray(e.sous_menu), enabled=e.actif))
        else:
            coche = None if e.coche is None else (lambda _e, c=e.coche: c)
            elements.append(
                pystray.MenuItem(
                    e.libelle,
                    _appel(e.action) if e.action else None,
                    checked=coche,
                    radio=e.radio,
                    enabled=e.actif,
                )
            )
    return pystray.Menu(*elements)


class Icone:
    """Icône dans son propre fil (boucle pystray)."""

    def __init__(self, entrees: Sequence[Entree], statut: str = "pret"):
        self._icone = pystray.Icon("say4win", image(statut), "say4win", vers_pystray(entrees))
        self._prete = threading.Event()
        self._fil = threading.Thread(target=self._executer, name="icone", daemon=True)

    def _executer(self) -> None:
        def installer(icone):
            icone.visible = True
            self._prete.set()

        try:
            self._icone.run(setup=installer)
        finally:
            self._prete.set()

    def demarrer(self, delai: float = 5.0) -> bool:
        self._fil.start()
        return self._prete.wait(delai)

    def mettre_a_jour(self, entrees: Sequence[Entree], statut: str, titre: str) -> None:
        self._icone.icon = image(statut)
        self._icone.title = titre[:127]
        self._icone.menu = vers_pystray(entrees)
        self._icone.update_menu()

    def notifier(self, message: str, titre: str = "say4win") -> None:
        try:
            self._icone.notify(message, titre)
        except Exception:
            journal.exception("Notification impossible")

    def arreter(self) -> None:
        self._icone.stop()
        self._fil.join(5)
