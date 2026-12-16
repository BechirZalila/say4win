import sys
import threading
import time

import pytest

from say4win.panneau import MARGE_BAS, position_initiale

ZONE = (0, 0, 1920, 1040)  # écran 1920 × 1080, barre des tâches de 40 px
VIRTUEL = (-1920, 0, 1920, 1080)  # second écran à gauche


def test_position_par_defaut_en_bas_au_centre():
    assert position_initiale((200, 50), ZONE, VIRTUEL, None) == (860, 1040 - 50 - MARGE_BAS)


def test_position_memorisee_utilisee_meme_sur_un_autre_ecran():
    assert position_initiale((200, 50), ZONE, VIRTUEL, (-1500, 300)) == (-1500, 300)


@pytest.mark.parametrize("memorisee", [(-3000, 300), (1800, 300), (100, 1060), (100, -10)])
def test_position_memorisee_hors_ecran_ignoree(memorisee):
    # Écran débranché depuis, ou panneau qui dépasserait du bord.
    assert position_initiale((200, 50), ZONE, VIRTUEL, memorisee) == (860, 934)


# Fenêtre réelle

if sys.platform == "win32":
    from say4win.panneau import (
        GWL_EXSTYLE,
        WS_EX_NOACTIVATE,
        WS_EX_TOPMOST,
        Panneau,
        _user32,
    )


def attendre(condition, delai=3.0):
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        if condition():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def panneau():
    appels = []
    p = Panneau(
        sur_pause=lambda: appels.append("pause"),
        sur_arret=lambda: appels.append("arret"),
        sur_deplacement=lambda x, y: appels.append(("deplace", x, y)),
        position_memorisee=lambda: None,
    )
    p.appels = appels
    assert p.demarrer()
    yield p
    p.detruire()


@pytest.mark.windows
def test_panneau_au_dessus_et_sans_activation(panneau):
    panneau.montrer()
    assert attendre(lambda: panneau.etat()["visible"])
    style = _user32.GetWindowLongPtrW(panneau._hwnd, GWL_EXSTYLE)
    assert style & WS_EX_NOACTIVATE
    assert style & WS_EX_TOPMOST
    assert _user32.IsWindowVisible(panneau._hwnd)


@pytest.mark.windows
def test_enchainement_attente_lecture_pause_fin(panneau):
    panneau.montrer()
    assert attendre(lambda: panneau.etat()["mode"] == "attente")
    panneau.jouer()
    assert attendre(lambda: panneau.etat()["mode"] == "lecture")
    panneau.pause(True)
    assert attendre(lambda: panneau.etat()["mode"] == "pause")
    panneau.jouer()  # un nouveau segment pendant la pause ne la lève pas
    time.sleep(0.1)
    assert panneau.etat()["mode"] == "pause"
    panneau.pause(False)
    assert attendre(lambda: panneau.etat()["mode"] == "lecture")
    panneau.fermer()
    assert attendre(lambda: not panneau.etat()["visible"])
    assert not _user32.IsWindowVisible(panneau._hwnd)


@pytest.mark.windows
def test_une_nouvelle_lecture_annule_la_fermeture_prevue(panneau):
    panneau.montrer()
    panneau.fermer(0.3)
    panneau.montrer()
    time.sleep(0.6)
    assert panneau.etat()["visible"]


@pytest.mark.windows
def test_fermeture_differee(panneau):
    panneau.montrer()
    panneau.fermer(0.3)
    time.sleep(0.1)
    assert panneau.etat()["visible"]
    assert attendre(lambda: not panneau.etat()["visible"])


@pytest.mark.windows
def test_boutons_pause_et_arret(panneau):
    panneau.montrer()
    assert attendre(lambda: panneau.etat()["visible"])

    def cliquer(nom):
        g, h, d, b = panneau._boutons()[nom]
        x, y = int((g + d) / 2), int((h + b) / 2)
        panneau._canevas.event_generate("<ButtonPress-1>", x=x, y=y)
        panneau._canevas.event_generate("<ButtonRelease-1>", x=x, y=y)

    panneau.appeler(lambda: cliquer("pause")).result(2)
    panneau.appeler(lambda: cliquer("arret")).result(2)
    assert panneau.appels == ["pause", "arret"]


@pytest.mark.windows
def test_deplacement_memorise(panneau):
    panneau.montrer()
    assert attendre(lambda: panneau.etat()["visible"])
    x0, y0 = panneau.etat()["position"]

    def glisser():
        c = panneau._canevas
        c.event_generate("<ButtonPress-1>", x=5, y=5, rootx=x0 + 5, rooty=y0 + 5)
        c.event_generate("<B1-Motion>", x=5, y=5, rootx=x0 - 95, rooty=y0 - 45)
        c.event_generate("<ButtonRelease-1>", x=5, y=5, rootx=x0 - 95, rooty=y0 - 45)

    panneau.appeler(glisser).result(2)
    assert panneau.appels == [("deplace", x0 - 100, y0 - 50)]
    assert panneau.etat()["position"] == (x0 - 100, y0 - 50)


@pytest.mark.windows
def test_detruire_arrete_le_fil():
    p = Panneau(sur_pause=lambda: None, sur_arret=lambda: None)
    assert p.demarrer()
    p.detruire()
    assert not p._fil.is_alive()
    assert threading.active_count() >= 1
