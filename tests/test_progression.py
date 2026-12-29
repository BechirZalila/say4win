"""Fenêtre de progression de la mise à jour (CONCEPTION.md, 6.4)."""

import time

import pytest

from say4win.i18n import definir_langue
from say4win.progression import FenetreMiseAJour, texte_progression

MO = 1 << 20


@pytest.fixture(autouse=True)
def francais():
    definir_langue("fr")
    yield
    definir_langue("fr")


def test_texte_de_la_progression():
    assert texte_progression(0, 38 * MO) == "Téléchargement : 0 % (0 sur 38 Mo)"
    assert texte_progression(19 * MO, 38 * MO) == "Téléchargement : 50 % (19 sur 38 Mo)"
    assert texte_progression(12 * MO, None) == "Téléchargement : 12 Mo"


def attendre(condition, delai=3.0):
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        if condition():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def fenetre():
    annulations = []
    f = FenetreMiseAJour("9.9.9", lambda: annulations.append(1))
    f.annulations = annulations
    assert f.demarrer()
    yield f
    f.fermer()


@pytest.mark.windows
def test_la_fenetre_suit_le_telechargement_puis_l_installation(fenetre):
    fenetre.avancer(19 * MO, 38 * MO)
    assert attendre(lambda: fenetre.affiche.get("valeur") == 50)
    assert "50 %" in fenetre.affiche["texte"]
    assert fenetre.affiche["bouton"]
    fenetre.installer()
    # L'installateur se lance : l'annulation n'est plus possible.
    assert attendre(lambda: not fenetre.affiche["bouton"])
    fenetre.cliquer()
    time.sleep(0.2)
    assert fenetre.annulations == []
    assert fenetre.ouverte


@pytest.mark.windows
def test_annuler_previent_une_fois_et_ferme(fenetre):
    fenetre.cliquer()
    assert attendre(lambda: not fenetre.ouverte)
    assert fenetre.annulations == [1]


@pytest.mark.windows
def test_un_echec_reste_lisible_jusqu_a_la_fermeture(fenetre):
    fenetre.echouer("Mise à jour impossible : réseau")
    assert attendre(lambda: fenetre.affiche["texte"] == "Mise à jour impossible : réseau")
    time.sleep(0.2)
    assert fenetre.ouverte
    fenetre.cliquer()
    assert attendre(lambda: not fenetre.ouverte)
    assert fenetre.annulations == []


@pytest.mark.windows
def test_fermer_arrete_le_fil(fenetre):
    fenetre.fermer()
    assert not fenetre.ouverte
    fenetre.fermer()  # sans effet la seconde fois
