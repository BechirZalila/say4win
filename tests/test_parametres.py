import json
import threading

import pytest

from say4win.parametres import (
    Parametres,
    Surveillant,
    charger,
    chemin_par_defaut,
    ecrire,
    valider,
)


@pytest.fixture
def chemin(tmp_path):
    return tmp_path / "say4win" / "parametres.json"


def ecrire_json(chemin, donnees):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(donnees, ensure_ascii=False), encoding="utf-8")


def test_valeurs_par_defaut_de_la_conception():
    assert Parametres().en_json() == {
        "version": 1,
        "raccourci": "alt+esc",
        "langues": ["fr", "en", "ar"],
        "voix": {"fr": "fr-FR-DeniseNeural", "en": "en-US-AriaNeural", "ar": "ar-TN-ReemNeural"},
        "debit": "+0%",
        "demarrage_auto": True,
        "interface": "auto",
        "panneau": True,
        "panneau_position": None,
        "mises_a_jour": True,
    }


def test_chemin_dans_appdata(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert chemin_par_defaut() == tmp_path / "say4win" / "parametres.json"


def test_fichier_absent_cree_avec_les_valeurs_par_defaut(chemin):
    chargement = charger(chemin)
    assert chargement.parametres == Parametres()
    assert chargement.invalides == [] and not chargement.illisible
    assert json.loads(chemin.read_text(encoding="utf-8")) == Parametres().en_json()


@pytest.mark.parametrize("contenu", ["{ pas du json", "[1, 2]", "", "null"])
def test_fichier_corrompu_valeurs_par_defaut_sans_l_ecraser(chemin, contenu):
    chemin.parent.mkdir(parents=True)
    chemin.write_text(contenu, encoding="utf-8")
    chargement = charger(chemin)
    assert chargement.illisible
    assert chargement.parametres == Parametres()
    assert chemin.read_text(encoding="utf-8") == contenu


def test_aller_retour_ecriture_lecture(chemin):
    parametres = Parametres(
        raccourci="ctrl+alt+s",
        langues=("en", "de"),
        voix={"en": "en-GB-SoniaNeural", "de": "de-DE-KatjaNeural"},
        debit="-25%",
        demarrage_auto=False,
        interface="en",
    )
    ecrire(parametres, chemin)
    chargement = charger(chemin)
    assert chargement.parametres == parametres
    assert chargement.invalides == []


def test_ecriture_en_utf8_lisible(chemin):
    ecrire(Parametres(), chemin)
    texte = chemin.read_text(encoding="utf-8")
    assert texte.startswith('{\n  "version": 1,')
    assert not list(chemin.parent.glob("*.tmp"))


def test_bom_utf8_accepte(chemin):
    chemin.parent.mkdir(parents=True)
    chemin.write_text('{"debit": "+10%"}', encoding="utf-8-sig")
    assert charger(chemin).parametres.debit == "+10%"


def test_champs_absents_par_defaut_sans_signalement():
    parametres, invalides = valider({"raccourci": "ctrl+alt+r"})
    assert parametres == Parametres(raccourci="ctrl+alt+r")
    assert invalides == []


@pytest.mark.parametrize(
    ("champ", "valeur"),
    [
        ("raccourci", "alt+inconnu"),
        ("raccourci", "a"),
        ("raccourci", 42),
        ("langues", []),
        ("langues", ["fr", "xx"]),
        ("langues", "fr"),
        ("debit", "rapide"),
        ("debit", "+200%"),
        ("debit", "-60%"),
        ("debit", 10),
        ("demarrage_auto", "oui"),
        ("interface", "de"),
        ("panneau", "oui"),
        ("panneau_position", [1, 2, 3]),
        ("mises_a_jour", "oui"),
        ("panneau_position", ["a", 2]),
        ("panneau_position", [True, 2]),
        ("panneau_position", [10**6, 0]),
        ("voix", ["fr-FR-DeniseNeural"]),
    ],
)
def test_champ_invalide_remplace_par_sa_valeur_par_defaut(champ, valeur):
    parametres, invalides = valider({champ: valeur})
    assert invalides == [champ]
    assert getattr(parametres, champ) == getattr(Parametres(), champ)


def test_un_champ_invalide_n_empeche_pas_les_autres(chemin):
    ecrire_json(chemin, {"raccourci": "???", "debit": "+50%", "interface": "fr"})
    chargement = charger(chemin)
    assert chargement.invalides == ["raccourci"]
    assert chargement.parametres == Parametres(debit="+50%", interface="fr")


def test_version_inconnue_signalee_mais_champs_lus():
    parametres, invalides = valider({"version": 2, "debit": "+10%"})
    assert invalides == ["version"]
    assert parametres.debit == "+10%"


@pytest.mark.parametrize(("ecrit", "normalise"), [("+5%", "+5%"), ("-0%", "+0%"), ("0%", None)])
def test_debit_normalise(ecrit, normalise):
    parametres, invalides = valider({"debit": ecrit})
    if normalise is None:
        assert invalides == ["debit"]
    else:
        assert parametres.debit == normalise


def test_raccourci_normalise_en_minuscules():
    assert valider({"raccourci": "Ctrl+Alt+S"})[0].raccourci == "ctrl+alt+s"


def test_langues_dedoublonnees():
    assert valider({"langues": ["fr", "FR", "en"]})[0].langues == ("fr", "en")


def test_voix_d_une_autre_langue_refusee():
    parametres, invalides = valider({"voix": {"fr": "en-US-AriaNeural"}})
    assert invalides == ["voix.fr"]
    assert parametres.voix["fr"] == "fr-FR-DeniseNeural"


def test_voix_d_autres_regions_et_multilingues_acceptees():
    voix = {
        "fr": "fr-CA-SylvieNeural",
        "en": "en-US-AvaMultilingualNeural",
        "ar": "ar-EG-SalmaNeural",
    }
    parametres, invalides = valider({"voix": voix})
    assert invalides == [] and dict(parametres.voix) == voix


def test_langue_active_sans_voix_desactivee():
    parametres, invalides = valider({"langues": ["fr", "de"]})
    assert parametres.langues == ("fr",)
    assert invalides == ["voix.de"]


def test_aucune_langue_lisible_retour_aux_langues_par_defaut():
    parametres, invalides = valider({"langues": ["de"]})
    assert parametres.langues == ("fr", "en", "ar")
    assert invalides == ["voix.de"]


def test_voix_des_langues_inactives_conservees():
    parametres, _ = valider({"langues": ["fr"], "voix": {"en": "en-GB-SoniaNeural"}})
    assert parametres.voix["en"] == "en-GB-SoniaNeural"


# Surveillance du fichier


def test_surveillant_signale_une_modification(chemin):
    ecrire(Parametres(), chemin)
    vu = threading.Event()
    surveillant = Surveillant(chemin, vu.set, periode=0.02)
    surveillant.demarrer()
    try:
        assert not vu.wait(0.15)
        ecrire(Parametres(debit="+20%"), chemin)
        assert vu.wait(2)
    finally:
        surveillant.arreter()


def test_surveillant_signale_la_creation_et_survit_a_une_erreur(chemin):
    appels = []

    def rappel():
        appels.append(1)
        raise RuntimeError("rechargement raté")

    surveillant = Surveillant(chemin, rappel, periode=0.02)
    surveillant.demarrer()
    try:
        ecrire(Parametres(), chemin)
        for _ in range(100):
            if appels:
                break
            threading.Event().wait(0.02)
        ecrire(Parametres(debit="+20%"), chemin)
        for _ in range(100):
            if len(appels) >= 2:
                break
            threading.Event().wait(0.02)
        assert len(appels) == 2
    finally:
        surveillant.arreter()


def test_surveillant_ignore_une_ecriture_connue(chemin):
    ecrire(Parametres(), chemin)
    vu = threading.Event()
    surveillant = Surveillant(chemin, vu.set, periode=0.02)
    surveillant.demarrer()
    try:
        ecrire(Parametres(debit="+20%"), chemin)
        surveillant.connaitre()
        assert not vu.wait(0.2)
    finally:
        surveillant.arreter()


def test_panneau_et_position_aller_retour(chemin):
    parametres = Parametres(panneau=False, panneau_position=(-1200, 840))
    ecrire(parametres, chemin)
    assert json.loads(chemin.read_text(encoding="utf-8"))["panneau_position"] == [-1200, 840]
    assert charger(chemin).parametres == parametres


def test_position_nulle_acceptee():
    parametres, invalides = valider({"panneau_position": None})
    assert invalides == [] and parametres.panneau_position is None
