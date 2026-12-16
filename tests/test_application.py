import asyncio
import concurrent.futures
import threading
import uuid

import pytest

from say4win.application import Bascule, BoucleDeFond, DejaLance, InstanceUnique


@pytest.fixture
def boucle():
    fond = BoucleDeFond()
    yield fond
    fond.fermer()


class LectureControlee:
    """Lecture qui dure jusqu'à ce que le test la libère, et note son annulation."""

    def __init__(self, erreur=None):
        self.textes = []
        self.commencee = threading.Event()
        self.annulee = threading.Event()
        self.erreur = erreur
        self.liberer = None

    async def __call__(self, texte):
        self.textes.append(texte)
        self.liberer = asyncio.Event()
        self.commencee.set()
        if self.erreur:
            raise self.erreur
        try:
            await self.liberer.wait()
        except asyncio.CancelledError:
            self.annulee.set()
            raise


def test_un_appui_lit_la_selection(boucle):
    lecture = LectureControlee()
    bascule = Bascule(lambda: "Bonjour.", lecture, boucle.soumettre)
    assert bascule.appui() == "lecture"
    assert lecture.commencee.wait(2)
    assert lecture.textes == ["Bonjour."]
    assert bascule.en_lecture


def test_un_second_appui_arrete_la_lecture_sans_capturer(boucle):
    captures = []

    def capturer():
        captures.append(1)
        return "Bonjour."

    lecture = LectureControlee()
    bascule = Bascule(capturer, lecture, boucle.soumettre)
    bascule.appui()
    assert lecture.commencee.wait(2)
    assert bascule.appui() == "arret"
    assert lecture.annulee.wait(2)
    assert captures == [1]


def test_apres_l_arret_un_appui_relit(boucle):
    lecture = LectureControlee()
    bascule = Bascule(lambda: "x", lecture, boucle.soumettre)
    bascule.appui()
    lecture.commencee.wait(2)
    bascule.appui()
    lecture.annulee.wait(2)
    lecture.commencee.clear()
    assert bascule.appui() == "lecture"
    assert lecture.commencee.wait(2)
    assert lecture.textes == ["x", "x"]


@pytest.mark.parametrize("selection", [None, "", "   \n\t"])
def test_sans_selection_rien_n_est_lu(boucle, selection):
    signaux = []
    lecture = LectureControlee()
    bascule = Bascule(lambda: selection, lecture, boucle.soumettre, lambda c, e: signaux.append(c))
    assert bascule.appui() == "vide"
    assert lecture.textes == []
    assert signaux == ["selection_vide"]


def test_un_presse_papiers_bloque_ne_fait_pas_tomber_l_application(boucle):
    # Bogue de l'étape 2 : une erreur de capture (OpenClipboard refusé parce qu'une autre
    # application tient le presse-papiers) remontait dans la boucle du raccourci.
    signaux = []

    def capturer():
        raise OSError(5, "OpenClipboard", "Accès refusé.")

    lecture = LectureControlee()
    bascule = Bascule(capturer, lecture, boucle.soumettre, lambda c, e: signaux.append(c))
    assert bascule.appui() == "erreur"
    assert signaux == ["presse_papiers_indisponible"]
    assert lecture.textes == []


def test_un_echec_de_lecture_est_signale(boucle):
    signaux = threading.Event()
    recus = []

    def signaler(code, erreur):
        recus.append((code, erreur))
        signaux.set()

    lecture = LectureControlee(erreur=RuntimeError("pas de réseau"))
    bascule = Bascule(lambda: "x", lecture, boucle.soumettre, signaler)
    bascule.appui()
    assert signaux.wait(2)
    assert recus[0][0] == "echec_lecture"
    assert str(recus[0][1]) == "pas de réseau"
    assert not bascule.en_lecture


def test_fermer_la_boucle_coupe_la_lecture_en_cours():
    fond = BoucleDeFond()
    lecture = LectureControlee()
    Bascule(lambda: "x", lecture, fond.soumettre).appui()
    assert lecture.commencee.wait(2)
    fond.fermer()
    assert lecture.annulee.is_set()


@pytest.mark.windows
def test_une_deuxieme_instance_est_refusee():
    nom = f"Local\\say4win-test-{uuid.uuid4()}"
    premiere = InstanceUnique(nom)
    try:
        with pytest.raises(DejaLance):
            InstanceUnique(nom)
    finally:
        premiere.liberer()
    # Une fois libérée, une nouvelle instance peut démarrer.
    InstanceUnique(nom).liberer()


# Préparation des segments (étape 3)


def test_preparer_associe_a_chaque_segment_la_voix_de_sa_langue(caplog):
    import logging

    from say4win.application import preparer, reglages_depuis
    from say4win.parametres import Parametres

    texte = (
        "Ceci est un texte secret en français. "
        "This is a secret text written in English. "
        "هذا نص سري مكتوب باللغة العربية."
    )
    with caplog.at_level(logging.DEBUG):
        reglages = reglages_depuis(Parametres())
        segments = preparer(texte, reglages.detecteur, reglages.voix)
    assert [voix for _, voix in segments] == [
        "fr-FR-DeniseNeural",
        "en-US-AriaNeural",
        "ar-TN-ReemNeural",
    ]
    assert "fr,en,ar" in caplog.text
    assert "secret" not in caplog.text and "سري" not in caplog.text


def test_voix_unique_pour_toutes_les_langues():
    from say4win.application import reglages_depuis
    from say4win.parametres import Parametres

    reglages = reglages_depuis(Parametres(langues=("fr", "en")), "x-Voix")
    assert reglages.voix == {"fr": "x-Voix", "en": "x-Voix"}


# Paramètres et rechargement (étape 4)


class Signalements(list):
    def __call__(self, code, erreur=None, **valeurs):
        self.append((code, valeurs))

    def codes(self):
        return [code for code, _ in self]


def futur_reussi(texte):
    futur = concurrent.futures.Future()
    futur.set_result(texte)
    return futur


def futur_pris(_texte):
    from say4win.hotkey import RaccourciPris

    futur = concurrent.futures.Future()
    futur.set_exception(RaccourciPris(1409, "pris"))
    return futur


def ecrire_json(chemin, donnees):
    import json

    chemin.write_text(json.dumps(donnees), encoding="utf-8")


@pytest.fixture
def interface_restauree():
    from say4win import i18n

    avant = i18n._langue
    yield
    i18n._langue = avant


@pytest.fixture
def chemin(tmp_path, interface_restauree):
    return tmp_path / "parametres.json"


def test_premier_chargement_cree_le_fichier_sans_signalement(chemin):
    from say4win.application import Rechargeur

    signalements = Signalements()
    rechargeur = Rechargeur(chemin, signaler=signalements)
    assert chemin.exists()
    assert signalements == []
    assert rechargeur.reglages.voix["fr"] == "fr-FR-DeniseNeural"


def test_parametres_invalides_signales_au_demarrage(chemin):
    from say4win.application import Rechargeur

    ecrire_json(chemin, {"debit": "vite", "interface": "fr"})
    signalements = Signalements()
    Rechargeur(chemin, signaler=signalements)
    assert signalements == [("parametres_invalides", {"champs": "debit"})]


def test_fichier_illisible_signale_au_demarrage(chemin):
    from say4win.application import Rechargeur

    chemin.write_text("{ cassé", encoding="utf-8")
    signalements = Signalements()
    rechargeur = Rechargeur(chemin, signaler=signalements)
    assert signalements.codes() == ["parametres_illisibles"]
    assert rechargeur.parametres.debit == "+0%"


def test_rechargement_applique_voix_langues_et_debit(chemin):
    from say4win.application import Rechargeur

    signalements = Signalements()
    rechargeur = Rechargeur(chemin, signaler=signalements)
    ecrire_json(
        chemin,
        {"langues": ["en"], "voix": {"en": "en-GB-SoniaNeural"}, "debit": "+25%"},
    )
    rechargeur.recharger()
    assert rechargeur.reglages.voix == {"en": "en-GB-SoniaNeural"}
    assert rechargeur.reglages.detecteur.langues == ["en"]
    assert rechargeur.reglages.debit == "+25%"
    assert signalements.codes() == ["parametres_recharges"]


def test_rechargement_d_un_fichier_casse_garde_les_parametres(chemin):
    from say4win.application import Rechargeur

    ecrire_json(chemin, {"debit": "+25%"})
    signalements = Signalements()
    rechargeur = Rechargeur(chemin, signaler=signalements)
    chemin.write_text('{"debit": ', encoding="utf-8")
    rechargeur.recharger()
    assert rechargeur.parametres.debit == "+25%"
    assert "parametres_illisibles" in signalements.codes()


def test_rechargement_change_la_langue_de_l_interface(chemin):
    from say4win.application import Rechargeur
    from say4win.i18n import langue_courante

    ecrire_json(chemin, {"interface": "fr"})
    rechargeur = Rechargeur(chemin, signaler=Signalements())
    assert langue_courante() == "fr"
    ecrire_json(chemin, {"interface": "en"})
    rechargeur.recharger()
    assert langue_courante() == "en"


def test_rechargement_change_le_raccourci(chemin):
    from say4win.application import Rechargeur

    demandes = []
    signalements = Signalements()
    rechargeur = Rechargeur(
        chemin,
        signaler=signalements,
        changer_raccourci=lambda texte: demandes.append(texte) or futur_reussi(texte),
    )
    rechargeur.recharger()  # fichier inchangé : pas de demande
    ecrire_json(chemin, {"raccourci": "ctrl+alt+r"})
    rechargeur.recharger()
    assert demandes == ["ctrl+alt+r"]
    assert ("raccourci_change", {"raccourci": "ctrl+alt+r"}) in signalements


def test_raccourci_pris_au_rechargement_signale_et_ancien_conserve(chemin):
    from say4win.application import Rechargeur

    signalements = Signalements()
    rechargeur = Rechargeur(chemin, signaler=signalements, changer_raccourci=futur_pris)
    ecrire_json(chemin, {"raccourci": "ctrl+alt+r"})
    rechargeur.recharger()
    assert ("raccourci_conserve", {"nouveau": "ctrl+alt+r", "ancien": "alt+esc"}) in signalements


def test_raccourci_impose_en_ligne_de_commande_non_change(chemin):
    from say4win.application import Rechargeur

    demandes = []
    rechargeur = Rechargeur(
        chemin,
        signaler=Signalements(),
        changer_raccourci=lambda texte: demandes.append(texte) or futur_reussi(texte),
        raccourci_impose=True,
    )
    ecrire_json(chemin, {"raccourci": "ctrl+alt+r"})
    rechargeur.recharger()
    assert demandes == []


@pytest.mark.parametrize(
    ("code", "valeurs", "attendu"),
    [
        ("selection_vide", {}, "Aucun texte sélectionné."),
        ("parametres_invalides", {"champs": "debit"}, "valeurs par défaut utilisées pour : debit"),
        ("raccourci_conserve", {"nouveau": "a", "ancien": "b"}, "b reste actif"),
    ],
)
def test_messages_traduits(interface_restauree, code, valeurs, attendu):
    from say4win.application import message
    from say4win.i18n import definir_langue

    definir_langue("fr")
    assert attendu in message(code, **valeurs)


def test_message_d_echec_de_synthese_nomme_la_voix(interface_restauree):
    from say4win.application import message
    from say4win.i18n import definir_langue
    from say4win.synthese import ErreurSynthese

    definir_langue("en")
    texte = message("echec_lecture", ErreurSynthese("réseau", "en-US-AriaNeural"))
    assert texte.startswith("Speech synthesis failed with the voice en-US-AriaNeural")
