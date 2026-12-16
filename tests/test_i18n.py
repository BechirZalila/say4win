import re
import string
from pathlib import Path

import pytest

from say4win import i18n
from say4win.i18n import catalogue, choisir_langue, definir_langue, t

SOURCES = Path(__file__).parents[1] / "src" / "say4win"


@pytest.fixture(autouse=True)
def langue_restauree():
    avant = i18n._langue
    yield
    i18n._langue = avant


def champs(modele):
    return {nom for _, nom, _, _ in string.Formatter().parse(modele) if nom}


def test_memes_cles_en_francais_et_en_anglais():
    assert catalogue("fr").keys() == catalogue("en").keys()


def test_memes_variables_dans_les_deux_langues():
    for cle, modele in catalogue("fr").items():
        assert champs(modele) == champs(catalogue("en")[cle]), cle


def test_aucun_texte_vide():
    for code in i18n.LANGUES:
        assert all(valeur.strip() for valeur in catalogue(code).values())


def test_toute_cle_utilisee_dans_le_code_existe():
    utilisees = set()
    for fichier in SOURCES.rglob("*.py"):
        utilisees |= set(re.findall(r"""\bt\(\s*["']([\w.]+)["']""", fichier.read_text("utf-8")))
    assert utilisees, "aucun appel à t() trouvé"
    assert utilisees <= catalogue("fr").keys()


def test_traduction_avec_variables():
    definir_langue("fr")
    assert t("notif.raccourci_change", raccourci="alt+esc") == "Nouveau raccourci : alt+esc."
    definir_langue("en")
    assert t("notif.raccourci_change", raccourci="alt+esc") == "New shortcut: alt+esc."


def test_cle_inconnue_rendue_telle_quelle():
    assert t("cle.inexistante") == "cle.inexistante"


def test_langue_imposee_par_le_parametre_interface(monkeypatch):
    monkeypatch.setattr(i18n, "langue_windows", lambda: "fr")
    assert choisir_langue("en") == "en"
    assert choisir_langue("fr") == "fr"
    assert choisir_langue("auto") == "fr"


def test_langue_inconnue_refusee():
    with pytest.raises(ValueError):
        definir_langue("de")


@pytest.mark.windows
def test_langue_de_windows_reconnue():
    assert i18n.langue_windows() in {"fr", "en"}
