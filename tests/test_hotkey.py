import threading

import pytest

from say4win.hotkey import (
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    MOD_WIN,
    Raccourci,
    RaccourciInvalide,
    RaccourciPris,
    analyser,
)


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("alt+esc", (MOD_ALT, 0x1B)),
        ("ctrl+alt+space", (MOD_CONTROL | MOD_ALT, 0x20)),
        ("Ctrl + Alt + Space", (MOD_CONTROL | MOD_ALT, 0x20)),
        ("control+shift+s", (MOD_CONTROL | MOD_SHIFT, ord("S"))),
        ("win+alt+F12", (MOD_WIN | MOD_ALT, 0x7B)),
        ("alt+7", (MOD_ALT, ord("7"))),
        ("ctrl+alt+shift+f24", (MOD_CONTROL | MOD_ALT | MOD_SHIFT, 0x87)),
    ],
)
def test_analyser_les_raccourcis_valides(texte, attendu):
    assert analyser(texte) == attendu


@pytest.mark.parametrize(
    "texte",
    ["", "space", "ctrl+", "ctrl++space", "ctrl+ctrl+space", "hyper+space", "ctrl+alt+inconnue"],
)
def test_refuser_les_raccourcis_invalides(texte):
    with pytest.raises(RaccourciInvalide):
        analyser(texte)


# Combinaison peu susceptible d'être prise par une autre application.
RARE = "ctrl+alt+shift+f24"


def demarrer(raccourci):
    erreurs = []

    def cible():
        try:
            raccourci.executer()
        except Exception as erreur:
            erreurs.append(erreur)

    fil = threading.Thread(target=cible, daemon=True)
    fil.start()
    assert raccourci.pret.wait(5)
    return fil, erreurs


@pytest.mark.windows
def test_enregistrer_puis_arreter_le_raccourci():
    raccourci = Raccourci(RARE, lambda: None)
    fil, erreurs = demarrer(raccourci)
    raccourci.arreter()
    fil.join(5)
    assert not fil.is_alive()
    assert erreurs == []


@pytest.mark.windows
def test_un_raccourci_deja_pris_est_signale():
    premier = Raccourci(RARE, lambda: None)
    fil, _ = demarrer(premier)
    try:
        second = Raccourci(RARE, lambda: None)
        fil2, erreurs = demarrer(second)
        fil2.join(5)
        assert len(erreurs) == 1 and isinstance(erreurs[0], RaccourciPris)
    finally:
        premier.arreter()
        fil.join(5)


@pytest.mark.windows
def test_sur_pret_n_est_appele_qu_apres_un_enregistrement_reussi():
    # Bogue de l'étape 2 : « say4win prêt » s'affichait avant l'échec d'un raccourci pris.
    appels = []
    premier = Raccourci(RARE, lambda: None, sur_pret=lambda: appels.append("premier"))
    fil, _ = demarrer(premier)
    try:
        second = Raccourci(RARE, lambda: None, sur_pret=lambda: appels.append("second"))
        fil2, _ = demarrer(second)
        fil2.join(5)
    finally:
        premier.arreter()
        fil.join(5)
    assert appels == ["premier"]


@pytest.mark.windows
def test_le_raccourci_est_libere_a_l_arret():
    for _ in range(2):
        raccourci = Raccourci(RARE, lambda: None)
        fil, erreurs = demarrer(raccourci)
        raccourci.arreter()
        fil.join(5)
        assert erreurs == []


# Changement à chaud (étape 4)

RARE_2 = "ctrl+alt+shift+f23"


@pytest.mark.windows
def test_changer_de_raccourci_libere_l_ancien():
    raccourci = Raccourci(RARE, lambda: None)
    fil, erreurs = demarrer(raccourci)
    try:
        assert raccourci.changer(RARE_2).result(5) == RARE_2
        assert raccourci.texte == RARE_2
        # L'ancien est libre : une autre boucle peut le prendre ; le nouveau est pris.
        autre = Raccourci(RARE, lambda: None)
        fil_autre, erreurs_autre = demarrer(autre)
        autre.arreter()
        fil_autre.join(5)
        assert erreurs_autre == []
        pris = Raccourci(RARE_2, lambda: None)
        fil_pris, erreurs_pris = demarrer(pris)
        fil_pris.join(5)
        assert len(erreurs_pris) == 1 and isinstance(erreurs_pris[0], RaccourciPris)
    finally:
        raccourci.arreter()
        fil.join(5)
    assert erreurs == []


@pytest.mark.windows
def test_changer_vers_un_raccourci_pris_garde_l_ancien():
    occupant = Raccourci(RARE_2, lambda: None)
    fil_occupant, _ = demarrer(occupant)
    raccourci = Raccourci(RARE, lambda: None)
    fil, _ = demarrer(raccourci)
    try:
        with pytest.raises(RaccourciPris):
            raccourci.changer(RARE_2).result(5)
        assert raccourci.texte == RARE
        # L'ancien est toujours tenu par `raccourci`.
        doublon = Raccourci(RARE, lambda: None)
        fil_doublon, erreurs = demarrer(doublon)
        fil_doublon.join(5)
        assert len(erreurs) == 1 and isinstance(erreurs[0], RaccourciPris)
    finally:
        raccourci.arreter()
        occupant.arreter()
        fil.join(5)
        fil_occupant.join(5)


@pytest.mark.windows
def test_changer_vers_le_meme_raccourci_ecrit_autrement():
    raccourci = Raccourci(RARE, lambda: None)
    fil, _ = demarrer(raccourci)
    try:
        assert raccourci.changer("shift+ctrl+alt+F24").result(5) == "shift+ctrl+alt+F24"
    finally:
        raccourci.arreter()
        fil.join(5)


def test_changer_un_raccourci_mal_forme_echoue_tout_de_suite():
    with pytest.raises(RaccourciInvalide):
        Raccourci(RARE, lambda: None).changer("alt+")


def test_changer_sans_boucle_en_cours_echoue():
    with pytest.raises(RuntimeError):
        Raccourci(RARE, lambda: None).changer(RARE_2).result(1)


@pytest.mark.windows
def test_raccourci_pris_au_demarrage_tolere_puis_change():
    occupant = Raccourci(RARE, lambda: None)
    fil_occupant, _ = demarrer(occupant)
    echecs, prets = [], []
    raccourci = Raccourci(
        RARE,
        lambda: None,
        sur_pret=lambda: prets.append(1),
        tolerer_echec=True,
        sur_echec=echecs.append,
    )
    fil, erreurs = demarrer(raccourci)
    try:
        assert fil.is_alive() and erreurs == [] and prets == []
        assert len(echecs) == 1 and isinstance(echecs[0], RaccourciPris)
        assert not raccourci.actif
        # Le même raccourci, toujours pris, est refusé ; un autre est enregistré.
        with pytest.raises(RaccourciPris):
            raccourci.changer(RARE).result(5)
        assert raccourci.changer(RARE_2).result(5) == RARE_2
        assert raccourci.actif
    finally:
        raccourci.arreter()
        occupant.arreter()
        fil.join(5)
        fil_occupant.join(5)
