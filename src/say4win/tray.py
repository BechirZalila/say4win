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
NIN_BALLOONUSERCLICK = 0x0405
"""Message de Windows à l'icône quand l'utilisateur clique sur sa notification."""


def image(statut: str = "pret", taille: int = TAILLE) -> Image.Image:
    """Haut-parleur blanc et ondes sur un carré arrondi coloré selon l'état.

    Le dessin est défini sur une grille de 64 points, mise à l'échelle de `taille`.
    """
    k = taille / TAILLE

    def e(*valeurs: float) -> list[float]:
        return [v * k for v in valeurs]

    fond = COULEURS.get(statut, COULEURS["pret"])
    img = Image.new("RGBA", (taille, taille), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(e(2, 2, TAILLE - 3, TAILLE - 3), radius=14 * k, fill=fond)
    blanc = (255, 255, 255)
    d.rectangle(e(12, 25, 21, 39), fill=blanc)
    d.polygon([tuple(e(x, y)) for x, y in [(21, 25), (33, 14), (33, 50), (21, 39)]], fill=blanc)
    for rayon in (9, 17):
        boite = e(33 - rayon, 32 - rayon, 33 + rayon, 32 + rayon)
        d.arc(boite, start=-45, end=45, fill=blanc, width=max(1, round(4 * k)))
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


class _IconePystray(pystray.Icon):
    """Icône pystray qui signale aussi les clics sur ses notifications."""

    sur_clic_notification: Callable[[], None] = staticmethod(lambda: None)

    def _on_notify(self, wparam, lparam):
        if lparam == NIN_BALLOONUSERCLICK:
            self.sur_clic_notification()
        else:
            super()._on_notify(wparam, lparam)


class Icone:
    """Icône dans son propre fil (boucle pystray)."""

    def __init__(self, entrees: Sequence[Entree], statut: str = "pret"):
        self._icone = _IconePystray("say4win", image(statut), "say4win", vers_pystray(entrees))
        self._icone.sur_clic_notification = self._clic_notification
        self._action: Callable[[], None] | None = None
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

    def notifier(
        self,
        message: str,
        titre: str = "say4win",
        action: Callable[[], None] | None = None,
    ) -> None:
        """`action` est lancée par un clic sur la notification, tant qu'aucune autre ne l'a
        remplacée (Windows ne dit pas laquelle a été cliquée)."""
        self._action = action
        try:
            self._icone.notify(message, titre)
        except Exception:
            journal.exception("Notification impossible")

    def _clic_notification(self) -> None:
        action, self._action = self._action, None
        if action is None:
            return
        try:
            action()
        except Exception:
            journal.exception("Échec de l'action d'une notification")

    def arreter(self) -> None:
        self._icone.stop()
        self._fil.join(5)
