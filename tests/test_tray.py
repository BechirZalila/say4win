import pystray
import pytest

from say4win.menu import SEPARATEUR, Entree
from say4win.tray import COULEURS, NIN_BALLOONUSERCLICK, Icone, image, vers_pystray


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


# Clic sur une notification (étape 12)


@pytest.fixture
def icone(monkeypatch):
    icone = Icone([Entree("Titre", actif=False)])
    envoyees = []
    monkeypatch.setattr(icone._icone, "notify", lambda texte, titre: envoyees.append(texte))
    icone.envoyees = envoyees
    return icone


def test_cliquer_la_notification_lance_son_action(icone):
    appels = []
    icone.notifier("Version disponible", action=lambda: appels.append("maj"))
    assert icone.envoyees == ["Version disponible"]
    icone._icone._on_notify(0, NIN_BALLOONUSERCLICK)
    assert appels == ["maj"]


def test_une_notification_sans_action_remplace_la_precedente(icone):
    appels = []
    icone._icone._on_notify(0, NIN_BALLOONUSERCLICK)  # aucune notification : sans effet
    icone.notifier("Version disponible", action=lambda: appels.append("maj"))
    icone.notifier("Aucun texte sélectionné")
    icone._icone._on_notify(0, NIN_BALLOONUSERCLICK)
    assert appels == []


def test_un_clic_en_erreur_ne_bloque_pas_l_icone(icone):
    def echoue():
        raise RuntimeError("boum")

    icone.notifier("X", action=echoue)
    icone._icone._on_notify(0, NIN_BALLOONUSERCLICK)


@pytest.mark.windows
def test_le_message_de_windows_arrive_jusqu_a_l_action(monkeypatch):
    import threading

    import win32gui
    from pystray._util import win32

    icone = Icone([Entree("Titre", actif=False)])
    monkeypatch.setattr(icone._icone, "notify", lambda *_: None)
    clic = threading.Event()
    assert icone.demarrer()
    try:
        icone.notifier("Version disponible", action=clic.set)
        win32gui.PostMessage(icone._icone._hwnd, win32.WM_NOTIFY, 0, NIN_BALLOONUSERCLICK)
        assert clic.wait(3)
    finally:
        icone.arreter()
