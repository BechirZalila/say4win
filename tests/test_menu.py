import pytest

from say4win import i18n
from say4win.i18n import catalogue, definir_langue
from say4win.menu import (
    LANGUES_PROPOSEES,
    SEPARATEUR,
    Etat,
    construire,
    joli_raccourci,
    libelle_voix,
    voix_pour_activer,
    voix_proposees,
)
from say4win.parametres import Parametres
from say4win.voix import Voix

CONNUES = [
    Voix("fr-FR-YvetteNeural", "fr-FR", "Female"),
    Voix("fr-FR-YvesNeural", "fr-FR", "Male"),
    Voix("fr-CA-SylvieNeural", "fr-CA", "Female"),
    Voix("en-US-AriaNeural", "en-US", "Female"),
    Voix("en-US-AvaMultilingualNeural", "en-US", "Female"),
    Voix("ar-TN-ReemNeural", "ar-TN", "Female"),
    Voix("de-DE-KatjaNeural", "de-DE", "Female"),
]


@pytest.fixture(autouse=True)
def en_francais():
    avant = i18n._langue
    definir_langue("fr")
    yield
    i18n._langue = avant


class Actions:
    def __init__(self):
        self.appels = []

    def __getattr__(self, nom):
        return lambda *args: self.appels.append((nom, *args))


def entree(entrees, libelle):
    return next(e for e in entrees if e.libelle == libelle)


def libelles(entrees):
    return [e.libelle for e in entrees]


def menu(**etat):
    actions = Actions()
    valeurs = {"parametres": Parametres(), "raccourci": "alt+esc", "voix_connues": CONNUES}
    return construire(Etat(**(valeurs | etat)), actions), actions


def test_structure_du_menu():
    entrees, _ = menu()
    assert libelles(entrees) == [
        "say4win : prêt (Alt+Esc)",
        "-",
        "Lire le presse-papiers",
        "Arrêter la lecture",
        "-",
        "Voix",
        "Langues actives",
        "Débit",
        "-",
        "Afficher le panneau de lecture",
        "Lancer au démarrage de Windows",
        "Mises à jour",
        "Ouvrir le fichier de paramètres",
        "Ouvrir le dossier des journaux",
        "-",
        "À propos",
        "Quitter",
    ]
    assert entrees[1] is SEPARATEUR
    assert not entrees[0].actif


def test_menu_en_anglais():
    definir_langue("en")
    entrees, _ = menu()
    assert entrees[0].libelle == "say4win: ready (Alt+Esc)"
    assert "Read the clipboard" in libelles(entrees)


@pytest.mark.parametrize(
    ("statut", "libelle", "arret_actif"),
    [
        ("pret", "say4win : prêt (Alt+Esc)", False),
        ("lecture", "say4win : lecture en cours", True),
        ("erreur", "say4win : erreur (Alt+Esc)", False),
    ],
)
def test_statut_et_arret(statut, libelle, arret_actif):
    entrees, _ = menu(statut=statut)
    assert entrees[0].libelle == libelle
    assert entree(entrees, "Arrêter la lecture").actif is arret_actif


def test_actions_simples():
    entrees, actions = menu()
    for libelle in [
        "Lire le presse-papiers",
        "Afficher le panneau de lecture",
        "Lancer au démarrage de Windows",
        "Ouvrir le fichier de paramètres",
        "Ouvrir le dossier des journaux",
        "À propos",
        "Quitter",
    ]:
        entree(entrees, libelle).action()
    assert [nom for nom, *_ in actions.appels] == [
        "lire_presse_papiers",
        "basculer_panneau",
        "basculer_demarrage",
        "ouvrir_parametres",
        "ouvrir_journaux",
        "a_propos",
        "quitter",
    ]


@pytest.mark.parametrize("actif", [True, False])
def test_case_demarrage_reflete_le_registre(actif):
    entrees, _ = menu(demarrage_actif=actif)
    assert entree(entrees, "Lancer au démarrage de Windows").coche is actif


def test_voix_par_langue_active_avec_coche():
    entrees, actions = menu()
    voix = entree(entrees, "Voix").sous_menu
    assert libelles(voix) == ["Français", "Anglais", "Arabe"]
    francais = voix[0].sous_menu
    assert libelles(francais) == [
        "Denise (fr-FR)",
        "Henri (fr-FR)",
        "Yves (fr-FR)",
        "Yvette (fr-FR)",
        "Sylvie (fr-CA)",
    ]
    assert [e.coche for e in francais] == [True, False, False, False, False]
    assert all(e.radio for e in francais)
    francais[3].action()
    assert actions.appels == [("choisir_voix", "fr", "fr-FR-YvetteNeural")]


def test_voix_choisie_absente_de_la_liste_affichee():
    parametres = Parametres(
        voix={"fr": "fr-FR-HenriNeural", "en": "en-US-AriaNeural", "ar": "ar-TN-ReemNeural"}
    )
    noms = voix_proposees("fr", "fr-FR-HenriNeural", CONNUES)
    assert noms[:2] == ["fr-FR-HenriNeural", "fr-FR-DeniseNeural"]
    entrees, _ = menu(parametres=parametres)
    francais = entree(entrees, "Voix").sous_menu[0].sous_menu
    assert francais[0].libelle == "Henri (fr-FR)" and francais[0].coche


def test_voix_limitees_a_dix():
    connues = [Voix(f"en-US-Voix{i}Neural", "en-US", "Female") for i in range(30)]
    assert len(voix_proposees("en", "en-US-AriaNeural", connues)) == 10


def test_libelle_voix_multilingue():
    assert libelle_voix("en-US-AvaMultilingualNeural") == "Ava, multilingue (en-US)"
    assert libelle_voix("zh-CN-liaoning-XiaobeiNeural") == "liaoning-Xiaobei (zh-CN)"


def test_langues_actives_puis_proposees():
    entrees, actions = menu()
    langues = entree(entrees, "Langues actives").sous_menu
    assert libelles(langues)[:4] == ["Français", "Anglais", "Arabe", "Espagnol"]
    assert [e.coche for e in langues[:4]] == [True, True, True, False]
    entree(langues, "Allemand").action()
    assert actions.appels == [("basculer_langue", "de")]


def test_derniere_langue_active_non_retirable():
    entrees, _ = menu(parametres=Parametres(langues=("fr",)))
    langues = entree(entrees, "Langues actives").sous_menu
    assert not entree(langues, "Français").actif


def test_langue_sans_voix_connue_non_activable():
    entrees, _ = menu(voix_connues=[])
    langues = entree(entrees, "Langues actives").sous_menu
    assert not entree(langues, "Allemand").actif
    assert entree(langues, "Arabe").actif  # voix par défaut connue sans la liste


def test_voix_pour_activer():
    p = Parametres()
    assert voix_pour_activer("fr", p, []) == "fr-FR-DeniseNeural"
    assert voix_pour_activer("de", p, CONNUES) == "de-DE-KatjaNeural"
    assert voix_pour_activer("ja", p, CONNUES) is None


def test_debits_radio():
    entrees, actions = menu(parametres=Parametres(debit="+25%"))
    debits = entree(entrees, "Débit").sous_menu
    assert libelles(debits) == ["-25 %", "normal", "+25 %", "+50 %"]
    assert [e.coche for e in debits] == [False, False, True, False]
    debits[0].action()
    assert actions.appels == [("choisir_debit", "-25%")]


def test_noms_de_toutes_les_langues_proposees_traduits():
    for code in i18n.LANGUES:
        assert {f"langue.{c}" for c in LANGUES_PROPOSEES} <= catalogue(code).keys()


def test_joli_raccourci():
    assert joli_raccourci("ctrl+alt+space") == "Ctrl+Alt+Space"


def test_voix_alternatives_de_la_conception_toujours_proposees():
    # Bogue de l'étape 5 : Henri, absent de la liste publiée, manquait au menu.
    for code, alternative in [
        ("fr", "fr-FR-HenriNeural"),
        ("en", "en-US-GuyNeural"),
        ("ar", "ar-TN-HediNeural"),
    ]:
        assert alternative in voix_proposees(code, None, [])
    entrees, _ = menu(voix_connues=[])
    francais = entree(entrees, "Voix").sous_menu[0].sous_menu
    assert libelles(francais) == ["Denise (fr-FR)", "Henri (fr-FR)"]


@pytest.mark.parametrize("actif", [True, False])
def test_case_du_panneau(actif):
    entrees, _ = menu(parametres=Parametres(panneau=actif))
    assert entree(entrees, "Afficher le panneau de lecture").coche is actif


@pytest.mark.parametrize("actif", [True, False])
def test_sous_menu_des_mises_a_jour(actif):
    entrees, actions = menu(parametres=Parametres(mises_a_jour=actif))
    sous_menu = entree(entrees, "Mises à jour").sous_menu
    assert libelles(sous_menu) == ["Rechercher automatiquement", "Rechercher maintenant"]
    assert sous_menu[0].coche is actif
    assert sous_menu[1].coche is None
    for e in sous_menu:
        e.action()
    assert [nom for nom, *_ in actions.appels] == [
        "basculer_mises_a_jour",
        "rechercher_mises_a_jour",
    ]


def test_entree_d_installation_si_une_version_est_disponible():
    entrees, _ = menu()
    assert not any(e.libelle.startswith("Installer") for e in entrees)
    entrees, actions = menu(mise_a_jour="0.2.0")
    installer = entree(entrees, "Installer la version 0.2.0")
    assert entrees.index(installer) == entrees.index(entree(entrees, "À propos")) - 1
    installer.action()
    assert actions.appels == [("installer_mise_a_jour",)]
