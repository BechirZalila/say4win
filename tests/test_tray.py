import pystray
import pytest

from say4win.menu import SEPARATEUR, Entree
from say4win.tray import COULEURS, image, vers_pystray


@pytest.mark.parametrize("statut", sorted(COULEURS))
def test_image_par_statut(statut):
    img = image(statut)
    assert img.size == (64, 64)
    assert img.getpixel((6, 32))[:3] == COULEURS[statut]


def test_traduction_du_modele_vers_pystray():
    appels = []
    entrees = [
        Entree("Titre", actif=False),
        SEPARATEUR,
        Entree("Action", lambda: appels.append("action")),
        Entree("Case", lambda: appels.append("case"), coche=True),
        Entree(
            "Sous",
            sous_menu=(Entree("Radio", lambda: appels.append("radio"), coche=False, radio=True),),
        ),
    ]
    menu = vers_pystray(entrees)
    elements = list(menu.items)
    assert [e.text for e in elements] == ["Titre", "- - - -", "Action", "Case", "Sous"]
    assert elements[1] is pystray.Menu.SEPARATOR
    assert not elements[0].enabled
    assert elements[3].checked is True
    assert elements[2].checked is None
    radio = list(elements[4].submenu.items)[0]
    assert radio.radio and radio.checked is False
    # pystray appelle les actions avec (icône, entrée).
    elements[2](None)
    elements[3](None)
    radio(None)
    assert appels == ["action", "case", "radio"]


def test_une_action_en_erreur_ne_remonte_pas():
    def echoue():
        raise RuntimeError("boum")

    element = list(vers_pystray([Entree("X", echoue)]).items)[0]
    element(None)
