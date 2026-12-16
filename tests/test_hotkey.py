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
